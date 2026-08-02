"""IMAP 选信 + 拉正文，给 quote / reply 子命令使用。"""

from __future__ import annotations

import email
import email.policy
import imaplib
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import getaddresses, parsedate_to_datetime

import frontmatter
import mistune
from mistune.renderers.markdown import MarkdownRenderer

from mdmail.config import Account, Contacts

QUOTE_BEGIN = "<!-- mdmail:quote-begin -->"
QUOTE_END = "<!-- mdmail:quote-end -->"


class _QuoteMarkdownRenderer(MarkdownRenderer):
    def linebreak(self, token, state):
        return "\\\n"


_quote_md = mistune.create_markdown(
    hard_wrap=True,
    renderer=_QuoteMarkdownRenderer(),
)


@dataclass
class ReplyTarget:
    message_id: str
    references: list[str]
    subject: str
    from_: str
    date: str
    from_addr: str = ""
    to_addrs: list[str] = field(default_factory=list)
    cc_addrs: list[str] = field(default_factory=list)
    uid: str = ""
    sort_key: datetime = field(
        default_factory=lambda: datetime.min.replace(tzinfo=timezone.utc)
    )

    @property
    def reply_subject(self) -> str:
        s = self.subject.strip()
        prefixes = []
        for quote in (":", "："):
            for r in ("re", "回复", "答复"):
                prefixes.append(r + quote)

        return s if s.lower().startswith(tuple(prefixes)) else f"Re: {s}"


def _decode(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def _addrs(raw: str | None) -> list[str]:
    """从 To/Cc 头里抽出 addr_spec 列表（小写），跳过空项。"""
    if not raw:
        return []
    out: list[str] = []
    for _, addr in getaddresses([_decode(raw)]):
        a = (addr or "").strip().lower()
        if a:
            out.append(a)
    return out


def fetch_recent(
    account: Account,
    folder: str = "INBOX",
    count: int = 30,
) -> list[ReplyTarget]:
    targets = fetch_reply_targets(account, folder=folder, count=count)
    return [target for target in targets if target.message_id]


def fetch_reply_targets(
    account: Account,
    folder: str = "INBOX",
    count: int | None = None,
) -> list[ReplyTarget]:
    if not account.imap_host:
        raise RuntimeError(f"账户 {account.name!r} 没有配置 imap_host")

    with imaplib.IMAP4_SSL(account.imap_host, account.imap_port) as m:
        m.login(account.user, account.password)
        m.select(folder, readonly=True)
        typ, data = m.search(None, "ALL")
        if typ != "OK":
            raise RuntimeError(f"IMAP search failed: {typ}")
        ids = data[0].split()
        if count is not None:
            ids = ids[-count:]
        if not ids:
            return []
        fetched = _fetch_headers(m, ids)

    targets = _parse_targets(fetched)
    targets.sort(key=lambda t: t.sort_key, reverse=True)
    return targets


def _fetch_headers(m, ids: list[bytes]) -> list:
    fetched: list = []
    for offset in range(0, len(ids), 100):
        batch = ids[offset : offset + 100]
        typ, parts = m.fetch(
            b",".join(batch).decode(),
            "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES SUBJECT FROM TO CC DATE)])",
        )
        if typ != "OK":
            raise RuntimeError(f"IMAP fetch failed: {typ}")
        fetched.extend(parts)
    return fetched


def fetch_latest_from(
    account: Account,
    sender: str,
    folder: str = "INBOX",
) -> ReplyTarget:
    targets = fetch_reply_targets(account, folder=folder)
    return latest_from(targets, sender)


def latest_from(targets: list[ReplyTarget], sender: str) -> ReplyTarget:
    sender_lower = sender.strip().lower()
    matches = [
        target
        for target in targets
        if target.from_addr == sender_lower
    ]
    if not matches:
        raise LookupError(f"没有找到来自 {sender} 的邮件")

    target = max(matches, key=lambda item: item.sort_key)
    if not target.message_id:
        raise RuntimeError(f"来自 {sender} 的最新邮件缺少 Message-ID")
    if not target.uid:
        raise RuntimeError(f"来自 {sender} 的最新邮件缺少 UID")
    return target


def _parse_targets(fetched: list) -> list[ReplyTarget]:
    targets: list[ReplyTarget] = []
    for part in fetched:
        if not isinstance(part, tuple):
            continue
        meta = part[0] if isinstance(part[0], bytes) else b""
        uid_match = re.search(rb"UID (\d+)", meta)
        uid = uid_match.group(1).decode() if uid_match else ""
        msg = email.message_from_bytes(part[1])
        mid = (msg.get("Message-ID") or msg.get("Message-Id") or "").strip()
        refs = [r for r in (msg.get("References", "") or "").split() if r]
        date_str = ""
        sort_dt = datetime.min.replace(tzinfo=timezone.utc)
        try:
            dt = parsedate_to_datetime(msg.get("Date", ""))
            if dt:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                date_str = dt.strftime("%Y-%m-%d %H:%M")
                sort_dt = dt
        except Exception:
            pass
        targets.append(
            ReplyTarget(
                message_id=mid,
                references=refs,
                subject=_decode(msg.get("Subject")),
                from_=_decode(msg.get("From")),
                date=date_str,
                from_addr=next(iter(_addrs(msg.get("From"))), ""),
                to_addrs=_addrs(msg.get("To")),
                cc_addrs=_addrs(msg.get("Cc")),
                uid=uid,
                sort_key=sort_dt,
            )
        )
    return targets


def pick_with_fzf(targets: list[ReplyTarget]) -> ReplyTarget:
    if not targets:
        raise SystemExit("没有邮件可供选择")
    if not shutil.which("fzf"):
        raise SystemExit("未安装 fzf，请先安装：brew install fzf")

    lines = [
        f"{i}\t{t.date}\t{t.from_[:30]:<30}\t{t.subject}"
        for i, t in enumerate(targets)
    ]
    proc = subprocess.run(
        [
            "fzf",
            "--with-nth=2..",
            "--delimiter=\t",
            "--layout=reverse",
            "--prompt=引用哪封? > ",
        ],
        input="\n".join(lines),
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SystemExit("已取消")
    idx = int(proc.stdout.split("\t", 1)[0])
    return targets[idx]


def fetch_body(
    account: Account, target: ReplyTarget, folder: str = "INBOX"
) -> tuple[str, str]:
    """按 UID 拉一封信的正文，返回 (text, source) 其中 source ∈ {'plain','html','empty'}.

    优先 text/plain；若仅有 HTML 则用 html2text 兜底。
    """
    if not target.uid:
        raise RuntimeError("ReplyTarget 没有 UID（IMAP 服务器未返回？）")
    with imaplib.IMAP4_SSL(account.imap_host, account.imap_port) as m:
        m.login(account.user, account.password)
        m.select(folder, readonly=True)
        typ, fetched = m.uid("FETCH", target.uid, "(BODY.PEEK[])")
        if typ != "OK":
            raise RuntimeError(f"IMAP fetch body failed: {typ}")
        raw = next(
            (p[1] for p in fetched if isinstance(p, tuple)), None
        )
    if not raw:
        return "", "empty"

    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is None:
        return "", "empty"
    text = body.get_content()
    if body.get_content_type() == "text/html":
        import html2text

        h = html2text.HTML2Text()
        h.body_width = 0
        h.ignore_images = True
        return h.handle(text).strip(), "html"
    return text.strip(), "plain"


def _normalize_quote_text(text: str) -> str:
    return _quote_md(text).strip("\n")


def format_quote_block(target: ReplyTarget, text: str, source: str) -> str:
    """把原文格式化成 markdown 引用块（带 marker）。"""
    normalized = _normalize_quote_text(text) if text else ""
    lines = normalized.splitlines() if normalized else []
    quoted = "\n".join(f"> {ln}" if ln else ">" for ln in lines) or "> (空)"
    note = "" if source != "html" else "<!-- 原邮件仅含 HTML，转换可能有损，请校对 -->\n"
    header = f"On {target.date}, {target.from_} wrote:" if target.date else f"{target.from_} wrote:"
    return (
        f"{QUOTE_BEGIN}\n"
        f"\n"
        f"{note}"
        f"{header}\n"
        f"\n"
        f"{quoted}\n"
        f"\n"
        f"{QUOTE_END}\n"
    )


def strip_quote_markers(body: str) -> str:
    """把 marker 注释从正文中去掉（保留 `> ` 引用文本本身）。"""
    return body.replace(QUOTE_BEGIN, "").replace(QUOTE_END, "")


def replace_quote_block(body: str, new_block: str) -> str:
    """重写正文里既有的引用块；若不存在则追加到末尾。"""
    begin = body.find(QUOTE_BEGIN)
    end = body.find(QUOTE_END)
    if begin != -1 and end != -1 and end > begin:
        end_full = end + len(QUOTE_END)
        before = body[:begin].rstrip()
        after = body[end_full:].lstrip("\n")
        joined = (before + "\n\n" + new_block.rstrip() + "\n").lstrip("\n")
        return joined + ("\n" + after if after else "")
    base = body.rstrip()
    sep = "\n\n" if base else ""
    return base + sep + new_block.rstrip() + "\n"


def _alias_or_addr(addr: str, contacts: Contacts) -> str:
    """有别名用别名，否则原样返回邮箱地址。"""
    return contacts.lookup_alias(addr) or addr


def build_recipients(
    target: ReplyTarget,
    contacts: Contacts,
    own_addr: str,
    mode: str,
) -> tuple[list[str], list[str]]:
    """根据 reply 模式生成 (to, cc) 别名/地址列表。

    mode:
      - 'all'  : to=[原 From]，cc=原 To+Cc 去重去自己
      - 'only' : to=[原 From]，cc=[]
      - 'none' : to=[], cc=[]
    """
    if mode == "none":
        return [], []
    own = own_addr.strip().lower()
    if not target.from_addr:
        return [], []
    to = [_alias_or_addr(target.from_addr, contacts)]
    if mode == "only":
        return to, []
    seen = {target.from_addr.lower()}
    if own:
        seen.add(own)
    cc: list[str] = []
    for addr in target.to_addrs + target.cc_addrs:
        a = addr.lower()
        if a in seen:
            continue
        seen.add(a)
        cc.append(_alias_or_addr(addr, contacts))
    return to, cc


def prepare_reply_post(
    post: frontmatter.Post,
    target: ReplyTarget,
    contacts: Contacts,
    own_addr: str,
    text: str,
    source: str,
    reply_mode: str = "all",
) -> tuple[list[str], list[str]]:
    post.metadata["subject"] = target.reply_subject
    post.metadata["in_reply_to"] = target.message_id
    post.metadata["references"] = target.references + [target.message_id]

    to_list, cc_list = build_recipients(
        target, contacts, own_addr, reply_mode
    )
    if to_list:
        post.metadata["to"] = to_list
    if cc_list:
        post.metadata["cc"] = cc_list
    elif "cc" in post.metadata and reply_mode != "none":
        del post.metadata["cc"]

    block = format_quote_block(target, text, source)
    post.content = replace_quote_block(post.content, block)
    return to_list, cc_list
