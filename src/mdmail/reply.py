"""IMAP 拉最近邮件 + fzf 选择，组装回复 headers。"""

from __future__ import annotations

import email
import imaplib
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from mdmail.config import Account


@dataclass
class ReplyTarget:
    message_id: str
    references: list[str]
    subject: str
    from_: str
    date: str
    sort_key: datetime = field(
        default_factory=lambda: datetime.min.replace(tzinfo=timezone.utc)
    )

    @property
    def reply_subject(self) -> str:
        s = self.subject.strip()
        prefixes = ("re:", "回复:", "回复:", "答复:", "答复:")
        return s if s.lower().startswith(prefixes) else f"Re: {s}"


def _decode(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def fetch_recent(
    account: Account,
    folder: str = "INBOX",
    count: int = 30,
) -> list[ReplyTarget]:
    if not account.imap_host:
        raise RuntimeError(f"账户 {account.name!r} 没有配置 imap_host")

    with imaplib.IMAP4_SSL(account.imap_host, account.imap_port) as m:
        m.login(account.user, account.password)
        m.select(folder, readonly=True)
        typ, data = m.search(None, "ALL")
        if typ != "OK":
            raise RuntimeError(f"IMAP search failed: {typ}")
        ids = data[0].split()[-count:]
        if not ids:
            return []
        typ, fetched = m.fetch(
            b",".join(ids).decode(),
            "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES SUBJECT FROM DATE)])",
        )
        if typ != "OK":
            raise RuntimeError(f"IMAP fetch failed: {typ}")

    targets: list[ReplyTarget] = []
    for part in fetched:
        if not isinstance(part, tuple):
            continue
        msg = email.message_from_bytes(part[1])
        mid = (msg.get("Message-ID") or msg.get("Message-Id") or "").strip()
        if not mid:
            continue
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
                sort_key=sort_dt,
            )
        )
    targets.sort(key=lambda t: t.sort_key, reverse=True)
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
            "--prompt=回复哪封? > ",
        ],
        input="\n".join(lines),
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SystemExit("已取消")
    idx = int(proc.stdout.split("\t", 1)[0])
    return targets[idx]


def reply_headers(target: ReplyTarget) -> tuple[str, list[str], str]:
    """返回 (in_reply_to, references, reply_subject)。"""
    refs = target.references + [target.message_id]
    return target.message_id, refs, target.reply_subject
