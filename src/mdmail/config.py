"""账户与联系人配置。

accounts.toml 描述账户（host/port/user 等）和联系人别名；密码从 env 读取。
支持本地覆盖：accounts.local.toml / contacts.local.toml 不入库，可放个人覆盖。
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from email.headerregistry import Address
from pathlib import Path

from dotenv import load_dotenv


@dataclass
class Account:
    name: str
    smtp_host: str
    smtp_port: int
    user: str
    password_env: str
    display_name: str = ""
    imap_host: str | None = None
    imap_port: int = 993
    reply_to: str | None = None

    @property
    def password(self) -> str:
        pw = os.environ.get(self.password_env)
        if not pw:
            raise RuntimeError(
                f"账户 {self.name!r} 需要环境变量 {self.password_env}，"
                f"请在 .env 或 shell 中设置。"
            )
        return pw

    @property
    def from_address(self) -> Address:
        local, _, domain = self.user.partition("@")
        return Address(self.display_name or "", username=local, domain=domain)


@dataclass
class Contacts:
    """名字 → Address 映射，用于 frontmatter 里的 alias 解析。"""

    table: dict[str, Address] = field(default_factory=dict)

    def resolve(self, value: str) -> Address:
        """把字符串解析成 Address。

        支持三种形式：
          1. 别名：'lyc' → contacts['lyc']
          2. 纯邮箱：'foo@bar.com' → Address('', addr_spec=...)
          3. 'Name <foo@bar.com>'
        """
        v = value.strip()
        if v in self.table:
            return self.table[v]
        if "<" in v and v.endswith(">"):
            name, _, rest = v.partition("<")
            addr = rest[:-1].strip()
            return Address(name.strip().strip('"'), addr_spec=addr)
        if "@" in v:
            return Address("", addr_spec=v)
        raise KeyError(f"未知联系人别名：{v!r}（请在 contacts.toml 注册）")

    def lookup_alias(self, addr_spec: str) -> str | None:
        """按邮箱地址反查别名（仅看 addr，忽略 display name）。命中返回别名，否则 None。"""
        target = addr_spec.strip().lower()
        if not target:
            return None
        for alias, address in self.table.items():
            if address.addr_spec.lower() == target:
                return alias
        return None


def _load_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_accounts(root: Path | None = None) -> dict[str, Account]:
    """读取 accounts.toml（+ accounts.local.toml）。"""
    root = root or Path.cwd()
    load_dotenv(root / ".env", override=False)
    base = _load_toml(root / "accounts.toml")
    local = _load_toml(root / "accounts.local.toml")
    merged = _merge(base, local).get("accounts", {})

    out: dict[str, Account] = {}
    for name, data in merged.items():
        out[name] = Account(
            name=name,
            smtp_host=data["smtp_host"],
            smtp_port=int(data.get("smtp_port", 465)),
            user=data["user"],
            password_env=data["password_env"],
            display_name=data.get("display_name", ""),
            imap_host=data.get("imap_host"),
            imap_port=int(data.get("imap_port", 993)),
            reply_to=data.get("reply_to"),
        )
    return out


def load_contacts(root: Path | None = None) -> Contacts:
    """读取 contacts.toml（+ contacts.local.toml），返回 alias → Address 映射。"""
    root = root or Path.cwd()
    base = _load_toml(root / "contacts.toml")
    local = _load_toml(root / "contacts.local.toml")
    merged = _merge(base, local).get("contacts", {})

    table: dict[str, Address] = {}
    for alias, data in merged.items():
        if isinstance(data, str):
            table[alias] = Address("", addr_spec=data)
            continue
        local_part, _, domain = data["email"].partition("@")
        table[alias] = Address(
            data.get("name", ""), username=local_part, domain=domain
        )
    return Contacts(table=table)


def pick_account(
    accounts: dict[str, Account], name: str | None
) -> Account:
    if name:
        if name not in accounts:
            raise KeyError(f"未知账户：{name!r}（已注册：{list(accounts)}）")
        return accounts[name]
    if len(accounts) == 1:
        return next(iter(accounts.values()))
    if "default" in accounts:
        return accounts["default"]
    raise RuntimeError(
        f"需要在 frontmatter 用 `account:` 指定账户，已注册：{list(accounts)}"
    )
