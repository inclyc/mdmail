"""mdmail 命令行入口。"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from mdmail.config import load_accounts, load_contacts, pick_account
from mdmail.message import parse_md
from mdmail.render import render_md_to_html
from mdmail.reply import (
    build_recipients,
    fetch_body,
    fetch_recent,
    format_quote_block,
    pick_with_fzf,
    replace_quote_block,
)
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
@click.argument("md_path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--account", "account_override", default=None)
@click.option("--folder", default="INBOX")
@click.option("--count", default=30, type=int, help="拉取最近 N 封")
@click.option(
    "--reply",
    "reply_mode",
    type=click.Choice(["all", "only", "none"]),
    default="all",
    help="收件人模式：all=回复全部（默认），only=仅回复发件人，none=不写收件人",
)
@click.pass_context
def quote(
    ctx,
    md_path: Path,
    account_override: str | None,
    folder: str,
    count: int,
    reply_mode: str,
):
    """从 IMAP 选一封信，把 in_reply_to/references/subject/to/cc 写入 frontmatter，
    并在正文末尾追加 markdown 引用块（marker 之间）。不发送。

    md_path 可以不存在，会用最小 frontmatter 新建。
    """
    import frontmatter

    root = ctx.obj["root"]
    contacts = load_contacts(root)
    accounts = load_accounts(root)

    if md_path.exists():
        post = frontmatter.load(md_path)
    else:
        post = frontmatter.Post(content="")

    account_name = account_override or post.metadata.get("account")
    account = pick_account(accounts, account_name)
    if not post.metadata.get("account"):
        post.metadata["account"] = account.name

    targets = fetch_recent(account, folder=folder, count=count)
    target = pick_with_fzf(targets)

    text, source = fetch_body(account, target, folder=folder)
    block = format_quote_block(target, text, source)

    post.metadata["subject"] = target.reply_subject
    post.metadata["in_reply_to"] = target.message_id
    post.metadata["references"] = target.references + [target.message_id]

    to_list, cc_list = build_recipients(
        target, contacts, account.user, reply_mode
    )
    if to_list:
        post.metadata["to"] = to_list
    if cc_list:
        post.metadata["cc"] = cc_list
    elif "cc" in post.metadata and reply_mode != "none":
        del post.metadata["cc"]

    post.content = replace_quote_block(post.content, block)

    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
    click.echo(
        f"✓ 已写入 in_reply_to + 引用块到 {md_path}\n"
        f"  原邮件：{target.subject!r} ({target.from_})\n"
        f"  reply 模式：{reply_mode}  to={to_list or '∅'}  cc={cc_list or '∅'}\n"
        f"  请编辑裁剪引用，然后 mdmail reply {md_path}"
    )


@main.command()
@click.argument("md_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--account", "account_override", default=None)
@click.option("--dry-run", is_flag=True)
@click.pass_context
def reply(
    ctx,
    md_path: Path,
    account_override: str | None,
    dry_run: bool,
):
    """发送一封回复邮件：要求 frontmatter 已有 in_reply_to。
    通常先用 mdmail quote 准备引用块，编辑裁剪后再用 mdmail reply 发送。
    """
    root = ctx.obj["root"]
    contacts = load_contacts(root)
    accounts = load_accounts(root)
    draft = parse_md(md_path, contacts)
    if not draft.in_reply_to:
        raise click.UsageError(
            f"{md_path} frontmatter 缺少 in_reply_to。\n"
            f"  - 想引用既有邮件：先运行 mdmail quote {md_path}\n"
            f"  - 想发普通邮件：用 mdmail send {md_path}"
        )
    if not draft.subject.strip():
        raise click.UsageError(f"{md_path} frontmatter 缺少 subject")
    account = pick_account(accounts, account_override or draft.account)
    send_draft(draft, account, dry_run=dry_run)
    if not dry_run:
        click.echo(f"✓ 已回复 {md_path} ({account.name})")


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
