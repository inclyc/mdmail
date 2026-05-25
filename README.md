# mdmail

把每封邮件写成一个 `.md` 文件，用 git 持久化、用 SMTP 发出去。组织内多人多账户共用。

- **正文** 用 Markdown，`tables / fenced-code-blocks / task-list` 全开
- **元数据**（subject / to / cc / in_reply_to …）写在 frontmatter 里，整个邮件就是一个文件
- **账户** 用 `accounts.toml` 集中管理，**密码** 走环境变量（`.env` 或 shell 都行）
- **联系人别名** 用 `contacts.toml`，frontmatter 里直接 `to: [alice]`
- 支持 `mdmail reply`：用 fzf 从 IMAP 收件箱挑一封，自动写入 `In-Reply-To` / `References`

## 安装

```bash
git clone https://git.inclyc.cn/oparic/markdown-email.git
cd markdown-email
uv pip install -e .         # 或 pip install -e .
```

## 初始化配置

```bash
cp accounts.example.toml accounts.toml
cp contacts.example.toml contacts.toml
cp .env.example .env
# 改这三个文件：accounts/contacts 提交入库，.env 留在本地
```

`accounts.toml`：

```toml
[accounts.work]
display_name = "你的名字"
smtp_host    = "smtp.feishu.cn"   # 或 mail.cstnet.cn / smtp.gmail.com 等
smtp_port    = 465
imap_host    = "imap.feishu.cn"
user         = "you@example.com"
password_env = "WORK_SMTP_PASSWORD"
```

`.env`（不入库）：

```
WORK_SMTP_PASSWORD=...
```

## 写一封邮件

`mails/2026-05-26-周会.md`：

```markdown
---
account: work
subject: 周会纪要 2026-05-26
to:   [alice, bob]
cc:   [team]
---

# 周会纪要

- 完成了登录模块重构
- 下周联调
```

发出去：

```bash
mdmail send mails/2026-05-26-周会.md
mdmail send mails/2026-05-26-周会.md --dry-run    # 不发，只打印收件人
```

## 回复别人

写好 `.md`（`subject` 留空也行，会自动用 `Re: 原标题`），然后：

```bash
mdmail reply mails/reply.md
# fzf 弹出最近 30 封，挑一封即可；In-Reply-To / References 会自动注入
```

## 预览

```bash
mdmail render mails/2026-05-26-周会.md --out preview.html
open preview.html
```

## 其他命令

```bash
mdmail accounts                  # 列出已配置账户
mdmail --root ./other-repo send  # 切换配置目录
```

## frontmatter 字段

| 字段           | 必填 | 说明 |
| -------------- | ---- | ---- |
| `subject`      | 是   | 主题。reply 时可省略 |
| `to`           | 是   | 收件人，列表，元素是别名 / `foo@bar.com` / `"Name <foo@bar.com>"` |
| `cc`           | 否   | 抄送 |
| `bcc`          | 否   | 密送 |
| `account`      | 否   | 账户名，省略时若只有一个账户则用之，或用 `default` |
| `in_reply_to`  | 否   | 手工指定线程父邮件的 Message-Id |
| `references`   | 否   | 线程引用链 |
| `reply_to`     | 否   | 自定义 Reply-To |

## 多人协作建议

- `accounts.toml` 描述组织共用的服务器配置（host/port/user 模板）和你自己的账户名 → 入库
- `accounts.local.toml` 用来覆盖任何字段，**不入库**
- 邮件正文 `.md` 入库，可以做 review、可以追溯历史、可以批量改字
- 密码永远走 env / `.env`，**禁止** 出现在任何 `.toml` 或 `.md` 里

## 库 API

如果想在自己脚本里调用：

```python
from mdmail import send_md_file
send_md_file("mails/foo.md", dry_run=True)
```

或更细粒度：

```python
from mdmail import load_accounts, load_contacts, parse_md, send_draft
contacts = load_contacts()
accounts = load_accounts()
draft = parse_md("mails/foo.md", contacts)
send_draft(draft, accounts["work"])
```
