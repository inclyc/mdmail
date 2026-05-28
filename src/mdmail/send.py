"""SMTP 发送。"""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.policy import default as default_policy
from pathlib import Path

from mdmail.config import Account, Contacts, load_accounts, load_contacts, pick_account
from mdmail.message import MailDraft, parse_md
from mdmail.render import render_md_to_html
from mdmail.reply import strip_quote_markers


def _build_message(draft: MailDraft, account: Account) -> EmailMessage:
    msg = EmailMessage(policy=default_policy)
    msg["From"] = account.from_address
    msg["To"] = tuple(draft.to)
    msg["Subject"] = draft.subject
    if draft.cc:
        msg["Cc"] = tuple(draft.cc)
    reply_to = draft.reply_to or (
        account.reply_to and account.reply_to
    )
    if reply_to:
        msg["Reply-To"] = reply_to if not isinstance(reply_to, str) else reply_to
    if draft.in_reply_to:
        msg["In-Reply-To"] = draft.in_reply_to
        refs = draft.references or [draft.in_reply_to]
        msg["References"] = " ".join(refs)

    body_md = strip_quote_markers(draft.body_md)
    msg.set_content(body_md)
    html = render_md_to_html(body_md)
    msg.add_alternative(html, subtype="html")
    return msg


def send_draft(draft: MailDraft, account: Account, dry_run: bool = False) -> None:
    msg = _build_message(draft, account)
    recipients = [a.addr_spec for a in draft.to + draft.cc + draft.bcc]
    if dry_run:
        print(f"[dry-run] {account.user} → {recipients}  Subject: {draft.subject}")
        return
    with smtplib.SMTP_SSL(account.smtp_host, account.smtp_port) as srv:
        srv.login(account.user, account.password)
        srv.sendmail(account.from_address.addr_spec, recipients, msg.as_bytes())


def send_md_file(
    path: str | Path,
    *,
    root: Path | None = None,
    account_override: str | None = None,
    dry_run: bool = False,
) -> None:
    """高层入口：读文件、解析、发送。"""
    contacts = load_contacts(root)
    accounts = load_accounts(root)
    draft = parse_md(path, contacts)
    account = pick_account(accounts, account_override or draft.account)
    send_draft(draft, account, dry_run=dry_run)
