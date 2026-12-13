# LeveltPolisher.decide_target — 两次实测结果

> 记录时间：2026-12-10
> 相关代码：`app/agent/polisher/impls/levelt.py`
> 脚本：`script/test_levelt_target.py`、`script/test_levelt_target_real.py`
> 模型：DeepSeek（真实 API）

## 第一次：合成参数

### 参数

- `self_awareness`：简短人设
  > 你是在 QQ 上聊天的朋友，重视对方的感受，说话简洁自然；你记得与对方的一些共同话题。
- `scene`：手写的 1–3 条消息
- `related_concepts`：一条手写卡片（nvk）

### 结果

| 场景 | target |
| --- | --- |
| 在吗？今天好累。 | `回应对方的疲惫并关心其状态` |
| 先学 Python 还是 Rust？→ 想做项目/找工作 | `了解对方学编程的具体目标和背景，以便给出更贴合实际的建议` |
| 好的，收到。 | `确认并跟进 nvk 上次提到的问题` |

## 第二次：导出数据

### 参数

- `self_awareness`：真实 `app/agent/chatbot/prompt.py::SYSTEM_PROMPT`
- `scene`：`data/lancedb_export/history_messages.jsonl` 中的真实窗口
  - `recent-axis`：索引 295–307，Axis 命名对话
  - `tool-schema`：索引 265–279，小工具 / schema 对话
  - `report-request`：索引 270–281，“调完了给我汇报结果”
- `related_concepts`：`data/lancedb_export/reko_claims.jsonl` 中的 active claims，按 concept 汇总（作为卡片的近似）

### 结果

| 场景 | target |
| --- | --- |
| recent-axis | `回应 nvk 把新角色命名为 Axis 这件事，接住「轴」到「轴心」这个命名梗` |
| tool-schema | `确认 nvk 对查人画像工具结果的态度，并跟进他的下一步安排` |
| report-request | `向 nvk 汇报他要求的工具调用结果` |

## 对比结论

1. 合成参数得到的是**泛化目标**；真实数据得到的是**绑定具体上下文的目标**（Axis 命名梗、查人画像工具、汇报结果）。
2. 真实数据下目标长度 18–39 字，合成参数下 13–28 字。
3. 两次都是单一核心目标，无 Markdown，无 `user:` / `group:` id。
4. 真实 `SYSTEM_PROMPT` 中的工具指令没有把目标带偏。
5. 真实 scene 中大量拆分的 assistant 短消息被正确归纳。

## 注意

- 第二次的 `related_concepts` 用 claims 原文代替 ConceptCache 卡片；接入真实卡片后结果可能继续变化。
- 目标中出现展示名 `nvk` 是允许的；没有出现运行时 id。
