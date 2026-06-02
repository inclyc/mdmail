"""解析 .md 文件 frontmatter，构造 MailDraft。"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from email.headerregistry import Address
from pathlib import Path

import frontmatter

from mdmail.config import Contacts

logger = logging.getLogger(__name__)

_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


def _extract_local_images(md_text: str, md_dir: Path) -> list[tuple[Path, str]]:
    refs: list[tuple[Path, str]] = []
    for match in _IMAGE_RE.finditer(md_text):
        src = match.group(1).strip()
        if not src:
            continue
        if src.startswith(("http://", "https://", "data:")):
            continue
        img_path = (md_dir / src).resolve()
        refs.append((img_path, src))
    return refs


@dataclass
class MailDraft:
    """一封邮件的纯数据表示，账户由调用方决定。"""

    subject: str
    to: list[Address]
    cc: list[Address] = field(default_factory=list)
    bcc: list[Address] = field(default_factory=list)
    body_md: str = ""
    account: str | None = None
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    reply_to: Address | None = None
    image_refs: list[tuple[Path, str]] = field(default_factory=list)
    attachments: list[Path] = field(default_factory=list)


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(x) for x in value]


def _resolve_many(values: list[str], contacts: Contacts) -> list[Address]:
    return [contacts.resolve(v) for v in values]


def parse_md(path: str | Path, contacts: Contacts) -> MailDraft:
    """读 .md 文件并解析 frontmatter。

    必填字段：subject、to。
    可选：cc、bcc、account、in_reply_to、references、reply_to、attachments。
    正文中的本地图片 (![](path)) 自动检测用于 CID 嵌入。
    """
    path = Path(path)
    post = frontmatter.load(path)
    meta = post.metadata

    if "to" not in meta:
        raise ValueError(f"{path} 缺少 frontmatter 字段：to")

    reply_to_raw = meta.get("reply_to")

    all_refs = _extract_local_images(post.content, path.parent)
    image_refs: list[tuple[Path, str]] = []
    seen_paths: set[Path] = set()
    for img_path, src in all_refs:
        if not img_path.exists():
            logger.warning("图片不存在：%s", img_path)
            continue
        if img_path not in seen_paths:
            seen_paths.add(img_path)
            image_refs.append((img_path, src))

    attachments_raw = _as_list(meta.get("attachments"))
    attachments: list[Path] = []
    for a in attachments_raw:
        att_path = (path.parent / a).resolve()
        if not att_path.exists():
            raise FileNotFoundError(f"附件不存在：{att_path}")
        attachments.append(att_path)

    return MailDraft(
        subject=str(meta.get("subject", "")),
        to=_resolve_many(_as_list(meta["to"]), contacts),
        cc=_resolve_many(_as_list(meta.get("cc")), contacts),
        bcc=_resolve_many(_as_list(meta.get("bcc")), contacts),
        body_md=post.content,
        account=meta.get("account"),
        in_reply_to=meta.get("in_reply_to"),
        references=_as_list(meta.get("references")),
        reply_to=contacts.resolve(reply_to_raw) if reply_to_raw else None,
        image_refs=image_refs,
        attachments=attachments,
    )
