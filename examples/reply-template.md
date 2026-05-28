---
account: example
subject: 示例：回复对方邮件
to:
  - alice
cc:
  - team
# 通常用法：先 `mdmail quote reply.md` 自动写入 in_reply_to/references
# 并追加引用块到正文末尾，编辑裁剪后再 `mdmail reply reply.md` 发送。
# 也可以手工写 in_reply_to / references 跳过 quote 步骤：
# in_reply_to: <abc@example.com>
# references:
#   - <abc@example.com>
---

收到，已确认。下面是补充信息：

- 文档已经更新到最新版本
- 周五同步进展
