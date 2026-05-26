"""mdmail 命令行入口。"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from mdmail.config import load_accounts, load_contacts, pick_account
from mdmail.message import parse_md
from mdmail.render import render_md_to_html
from mdmail.reply import fetch_recent, pick_with_fzf, reply_headers
from mdmail.send import send_draft


@click.group()
@click.option(
    "--root",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="配置目录（accounts.toml 所在），默认当前目录",
)
@click.pass_context
def main(ctx: click.Context, root: Path | None):
    """mdmail：用 Markdown 文件持久化的邮件发送工具。"""
    ctx.ensure_object(dict)
    ctx.obj["root"] = root


@main.command()
@click.argument("md_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--account", "account_override", default=None, help="覆盖 frontmatter 中的 account")
@click.option(
    "--bcc",
    "bcc_extra",
    multiple=True,
    help="追加密送收件人（别名 / 邮箱 / 'Name <addr>'）",
)
@click.option("--dry-run", is_flag=True, help="不发，只打印将发给谁")
@click.pass_context
def send(
    ctx,
    md_path: Path,
    account_override: str | None,
    bcc_extra: tuple[str, ...],
    dry_run: bool,
):
    """发一封 .md 邮件。"""
    root = ctx.obj["root"]
    contacts = load_contacts(root)
    accounts = load_accounts(root)
    draft = parse_md(md_path, contacts)
    if not draft.subject.strip():
        raise click.UsageError(f"{md_path} frontmatter 缺少 subject")
    draft.bcc += [contacts.resolve(v) for v in bcc_extra]
    account = pick_account(accounts, account_override or draft.account)
    send_draft(draft, account, dry_run=dry_run)
    click.echo(f"✓ 已发送 {md_path} (账户: {account.name})" if not dry_run else "")


@main.command()
@click.argument("md_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--account", "account_override", default=None)
@click.option("--folder", default="INBOX")
@click.option("--count", default=30, type=int, help="拉取最近 N 封")
@click.option("--dry-run", is_flag=True)
@click.pass_context
def reply(
    ctx,
    md_path: Path,
    account_override: str | None,
    folder: str,
    count: int,
    dry_run: bool,
):
    """回复邮件：fzf 选目标，自动写入 in-reply-to / references。"""
    root = ctx.obj["root"]
    contacts = load_contacts(root)
    accounts = load_accounts(root)
    draft = parse_md(md_path, contacts)
    account = pick_account(accounts, account_override or draft.account)

    targets = fetch_recent(account, folder=folder, count=count)
    target = pick_with_fzf(targets)
    in_reply_to, refs, reply_subject = reply_headers(target)
    draft.in_reply_to = in_reply_to
    draft.references = refs
    if not draft.subject:
        draft.subject = reply_subject

    send_draft(draft, account, dry_run=dry_run)
    if not dry_run:
        click.echo(f"✓ 已回复 {target.subject!r} ({account.name})")


@main.command()
@click.argument("md_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--account", "account_override", default=None, help="覆盖 frontmatter 中的 account")
@click.option(
    "--to",
    "to_extra",
    multiple=True,
    required=True,
    help="转发收件人（别名 / 邮箱 / 'Name <addr>'），可多次指定",
)
@click.option("--cc", "cc_extra", multiple=True, help="转发抄送，可多次指定")
@click.option("--bcc", "bcc_extra", multiple=True, help="转发密送，可多次指定")
@click.option("--dry-run", is_flag=True, help="不发，只打印将发给谁")
@click.pass_context
def forward(
    ctx,
    md_path: Path,
    account_override: str | None,
    to_extra: tuple[str, ...],
    cc_extra: tuple[str, ...],
    bcc_extra: tuple[str, ...],
    dry_run: bool,
):
    """转发一封 .md 邮件给新收件人：subject 前加「（转发）」，原 to/cc 丢弃。"""
    root = ctx.obj["root"]
    contacts = load_contacts(root)
    accounts = load_accounts(root)
    draft = parse_md(md_path, contacts)
    if not draft.subject.strip():
        raise click.UsageError(f"{md_path} frontmatter 缺少 subject")
    draft.subject = f"（转发）{draft.subject}"
    draft.to = [contacts.resolve(v) for v in to_extra]
    draft.cc = [contacts.resolve(v) for v in cc_extra]
    draft.bcc = [contacts.resolve(v) for v in bcc_extra]
    account = pick_account(accounts, account_override or draft.account)
    send_draft(draft, account, dry_run=dry_run)
    click.echo(f"✓ 已转发 {md_path} (账户: {account.name})" if not dry_run else "")


@main.command()
@click.argument("md_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="输出 HTML 文件路径，省略则打到 stdout",
)
def render(md_path: Path, out: Path | None):
    """把 .md 渲染成最终发送用的 HTML，方便预览。"""
    md = md_path.read_text(encoding="utf-8")
    # 跳过 frontmatter 让预览更直观
    if md.startswith("---"):
        end = md.find("\n---", 3)
        if end != -1:
            md = md[end + 4 :].lstrip("\n")
    html = render_md_to_html(md)
    if out:
        out.write_text(html, encoding="utf-8")
        click.echo(f"✓ {out}")
    else:
        sys.stdout.write(html)


@main.command()
@click.pass_context
def accounts(ctx):
    """列出所有已配置账户。"""
    root = ctx.obj["root"]
    accs = load_accounts(root)
    if not accs:
        click.echo("(尚未配置任何账户，请创建 accounts.toml)")
        return
    for name, a in accs.items():
        click.echo(f"  {name:<10}  {a.user:<30}  {a.smtp_host}:{a.smtp_port}")


if __name__ == "__main__":
    main()
