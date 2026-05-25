---
account: example
subject: 示例：回复对方邮件
to:
  - alice
cc:
  - team
# 也可以手工指定 in_reply_to / references；不写时用 `mdmail reply` 通过 IMAP+fzf 自动选择
# in_reply_to: <abc@example.com>
# references:
#   - <abc@example.com>
---

收到，已确认。下面是补充信息：

- 文档已经更新到最新版本
- 周五同步进展
