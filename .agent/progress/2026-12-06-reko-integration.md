# 2026-12-06 — Reko 集成（extract + fetch）

## 已确认的改动

### 事件与触发

- `EventType` 增加 `"reko"`；`RekoEvent(Event)` 实现 `at / key / event_type`
- `RekoEvent` 是易失事件：`Application.emit` 只入队，不写事件日志、不重放
- `MessageHandler` 在回合结束后 emit：
  - 只有本回合真正调用了 `send_message`（`_has_sent_message`）才 emit
  - 快照 `agent.memory.work.get_messages()`，包含 tool_calls 与工具结果
  - emit 在释放 Agent 锁之后；失败只记录日志
- `RekoEvent.key = "reko"`（全局单 key）：所有抽取在 Dispatcher 中串行，
  claims 写入因此不需要额外锁

### 抽取（RekoHandler / extract）

- `RekoHandler.handle` → `to_thread(_process)` → 构造 prompt → AliasRegistry →
  工具 → 新 Agent（`SYSTEM_PROMPT`，`max_steps=48`）→ 审计日志
- prompt 包含：触发消息、允许的 concepts、最近 64 条记忆
  （含 tool_calls / 工具结果）
- 工具：
  - `search_claims` / `list_claims`：concept 白名单，返回 `C1/C2` 别名；
    输出带 `status, confidence, time`
  - `commit_claim`：唯一写入口；concept / confidence 校验；精确 hash 合并保留
    `first_seen`；`supersedes` 只接受别名，旧 claim 置 `superseded`
  - `search_history`：当前会话取证
- `AliasRegistry` 只存在于单次运行，id 不进入模型边界

### 检索（fetch tool）

- `reko` 工具，参数 `task: str`，无锁
- `RekoFetchTool(OpenAIFunction, Limit)`：`Limit=3`，按每次 invoke 的副本计数
  （每回合 3 次）
- 调用时启动 fetch 子代理：`FETCH_SYSTEM_PROMPT`，`max_steps=16`，
  只读工具 `search_claims(query, concept="")`（全局检索）与 `list_claims`
- 子代理以**自然语言回答**；claim 输出带 `status`，superseded 标注
- 不查历史；task 必须由 ChatAgent 描述清楚
- 不设隐私边界（需求出现前不做）

### 存储

- `reko_claims` 读 API：`search_claims(concept=None)` 支持跨 concept 全局检索；
  `get_claim` / `claims_of` 按需过滤
- 启动时 `ensure_lancedb_tables` 建表
- 确认：单 key 串行后，claims 写入的并发风险解除

## 已知问题（非紧急，未处理）

1. 单 key 积压无上限/无背压；抽取慢时 reko 事件在内存中堆积
2. 每个回复回合都会触发抽取，无最小长度/频率门控
3. 链完整性：重新提出同一文本会覆盖 superseded 行、丢失 `superseded_by`；
   `supersedes` 与目标同 hash 时最终为 superseded
4. 64 条窗口按消息条数截断，可能切断一轮对话（孤立 tool_call / tool 结果）
5. `_has_sent_message` 只认 `send_message`，新增发送工具需同步扩展
6. `before` 索引依赖记忆只追加；trim 触发时可能错位
7. `event.py` 头注释仍写 `task.py`；`base.py` 的 key 注释与 reko 单 key 不一致
8. `EventLogger` codec 不支持 `reko`；误用 `submit(RekoEvent)` 会 critical 丢弃
9. 抽取子代理的 `search_history` 与 `persist_*` 并发读写 history 表
10. `extract.py` 与 `fetch.py` 的 claim 格式化函数重复

## 下一步

- 运行验证（尚未执行）
- 成本门控与 reko 事件背压
- claims GC 与链模型（见 `2026-12-06-reko-gc.md`）
