# mdmail

这是一个用 Markdown 编写、回复邮件的 Python 程序/库。

## 安装

安装命令行工具后，运行 `mdmail --help` 查看可用命令。

```sh
uv tool install --from markdown-email mdmail
```

在 Python 项目中使用时，安装 `markdown-email`，再用 `import mdmail` 导入。

```sh
uv add markdown-email
```

## 编写邮件

用 Markdown 编写的动机，主要是因为各大邮件服务端：

- 对纯文本编辑不够友好
- 对多级标题的风格需要手动操作
- 对收件人、抄送等联系人信息不够友好，例如 `Name <foo@bar.com>` ，许多邮件客户端只方便编辑 `foo@bar.com` 。


写一封邮件的方法大概是这样：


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

然后用 mdmail send 发送即可。
