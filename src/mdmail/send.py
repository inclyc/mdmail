"""SMTP 发送。"""

from __future__ import annotations

import email
import email.encoders as encoders
import mimetypes
import smtplib
import uuid
from email.message import EmailMessage
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.policy import default as default_policy
from pathlib import Path

from mdmail.config import Account, load_accounts, load_contacts, pick_account
from mdmail.message import MailDraft, parse_md
from mdmail.render import render_md_to_html
from mdmail.reply import strip_quote_markers


def _make_image_part(img_path: Path, cid: str) -> MIMEBase:
    with open(img_path, "rb") as f:
        img_data = f.read()
    mime_type, _ = mimetypes.guess_type(img_path)
    if mime_type is None:
        mime_type = "application/octet-stream"
    maintype, subtype = mime_type.split("/", 1)
    if maintype == "image":
        part = MIMEImage(img_data, _subtype=subtype)
    else:
        part = MIMEBase(maintype, subtype)
        part.set_payload(img_data)
        encoders.encode_base64(part)
    part["Content-ID"] = f"<{cid}>"
    part["Content-Disposition"] = "inline"
    return part


def _make_attachment_part(att_path: Path) -> MIMEBase:
    with open(att_path, "rb") as f:
        att_data = f.read()
    mime_type, _ = mimetypes.guess_type(att_path)
    if mime_type is None:
        mime_type = "application/octet-stream"
    maintype, subtype = mime_type.split("/", 1)
    part = MIMEBase(maintype, subtype)
    part.set_payload(att_data)
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", "attachment", filename=att_path.name)
    return part


def _build_mime_tree(
    body_md: str,
    html: str,
    image_refs: list[tuple[Path, str]],
    cid_map: dict[Path, str],
    attachments: list[Path],
) -> MIMEMultipart:
    """只构建 MIME 内容结构，不设 From/To/Subject 等消息头。"""
    inner = MIMEMultipart("alternative")
    inner.attach(MIMEText(body_md, "plain", "utf-8"))
    inner.attach(MIMEText(html, "html", "utf-8"))

    if not image_refs and not attachments:
        return inner

    if image_refs and not attachments:
        related = MIMEMultipart("related")
        related.attach(inner)
        for img_path, _ in image_refs:
            related.attach(_make_image_part(img_path, cid_map[img_path]))
        return related

    if not image_refs and attachments:
        mixed = MIMEMultipart("mixed")
        mixed.attach(inner)
        for att_path in attachments:
            mixed.attach(_make_attachment_part(att_path))
        return mixed

    related = MIMEMultipart("related")
    related.attach(inner)
    for img_path, _ in image_refs:
        related.attach(_make_image_part(img_path, cid_map[img_path]))
    mixed = MIMEMultipart("mixed")
    mixed.attach(related)
    for att_path in attachments:
        mixed.attach(_make_attachment_part(att_path))
    return mixed


def _apply_headers(msg: EmailMessage, draft: MailDraft, account: Account) -> None:
    msg["From"] = account.from_address
    msg["To"] = tuple(draft.to)
    msg["Subject"] = draft.subject
    if draft.cc:
        msg["Cc"] = tuple(draft.cc)
    reply_to = draft.reply_to or account.reply_to
    if reply_to:
        msg["Reply-To"] = reply_to if not isinstance(reply_to, str) else reply_to
    if draft.in_reply_to:
        msg["In-Reply-To"] = draft.in_reply_to
        refs = draft.references or [draft.in_reply_to]
        msg["References"] = " ".join(refs)


def _build_simple_message(
    draft: MailDraft, account: Account, body_md: str, html: str
) -> EmailMessage:
    msg = EmailMessage(policy=default_policy)
    _apply_headers(msg, draft, account)
    msg.set_content(body_md)
    msg.add_alternative(html, subtype="html")
    return msg


def _build_attached_message(
    draft: MailDraft, account: Account, body_md: str, html: str
) -> EmailMessage:
    cid_map: dict[Path, str] = {}
    for img_path, _ in draft.image_refs:
        if img_path not in cid_map:
            cid_map[img_path] = uuid.uuid4().hex[:12] + "@mdmail"
    for img_path, original_src in draft.image_refs:
        cid = cid_map[img_path]
        html = html.replace(f'src="{original_src}"', f'src="cid:{cid}"')

    content_root = _build_mime_tree(
        body_md,
        html,
        draft.image_refs,
        cid_map,
        draft.attachments,
    )
    msg = email.message_from_bytes(content_root.as_bytes(), policy=default_policy)
    _apply_headers(msg, draft, account)
    return msg


def _build_message(draft: MailDraft, account: Account) -> EmailMessage:
    body_md = strip_quote_markers(draft.body_md)
    html = render_md_to_html(body_md)

    has_images = bool(draft.image_refs)
    has_attachments = bool(draft.attachments)

    if not has_images and not has_attachments:
        return _build_simple_message(draft, account, body_md, html)
    else:
        return _build_attached_message(draft, account, body_md, html)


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
