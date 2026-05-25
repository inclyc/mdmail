"""mdmail：用 Markdown 文件持久化的邮件发送工具。"""

from mdmail.config import Account, load_accounts
from mdmail.message import MailDraft, parse_md
from mdmail.render import render_md_to_html
from mdmail.send import send_draft, send_md_file

__all__ = [
    "Account",
    "MailDraft",
    "load_accounts",
    "parse_md",
    "render_md_to_html",
    "send_draft",
    "send_md_file",
]
