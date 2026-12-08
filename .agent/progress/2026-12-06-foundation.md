# 2026-12-06 — 基础架构与 reko

## 事件系统（`app/event`）

- `Event`：抽象 `event_type()` / `at` / `key`；`EventType = Literal["message", "reko"]`；
  `Key = Hashable`
- `Inbox`：`asyncio.PriorityQueue` 按 `at` 取事件；队首在未来时等待，可被新事件打断
- `EventDispatcher`：无参构造；`register` 校验 `event_cls().event_type()`；
  pump 从 Inbox 取事件，按 key 入会话队列，每 key 一个 worker；`close()` 用哨兵清队列
- 已知问题：worker 被取消时跳过注销；相同 `at` 不保证先后

## Application（`app/application.py`）

- 持有 sender / dispatcher / logger / inbox
- `submit(event)`：落事件日志 → 去重 → 入队（MessageEvent）
- `emit(event)`：只入队，不落盘（RekoEvent）
- 关闭：`_closed` → 排空 submit → pump cancel → dispatcher.close →
  sender 排空 → 维护任务 → logger.close
- 维护：`snapshot(now - 7d)` + `prune_snapshots(keep=4)`，每 24h

## 存储

- `history_messages`：LanceDB；schema / data / client；`persist_user` / `persist_assistant`
- `event_logger`：SQLite（events / event_changes / snapshots），`EventLogger` + `SnapshotMixin`
- `reko_claims`：LanceDB；列 `concept / concept_type / claim_hash / status / at`；
  `Claim` 含五档 `confidence`、`evidence`（暂时为单条 str）
- `ensure_lancedb_tables` 在启动时建表
- 已知问题：`persist_user` 与 `persist_assistant` 并发写 LanceDB，未串行化

## Agent

- `AgentManager`：每 `(chat_id, chat_scope)` 一个 `AgentGuard`；
  `acquire(key, reply_to=...)` 独占并绑定回复对象
- `_create` 内调用 `always_remember` 回填最近 64 条，Agent 一进字典就是完整状态
- send / remember / recall 均为每 Agent 一份；会话信息由 `ContextArgs` 注入：
  `BeforeLoop` 发布 `chat_info` + 工具读取，`BeforeExec` 读取 round ctx
- send 工具重写 `__call__` 读 `chat_info`；`Outbox.__deepcopy__` 返回自身
- remember / recall 的 `where` 闭合到 `chat_scope + chat_id`
- polisher 改为从 `ctx.extra["chat_info"]` 读取会话范围
- 已知：pending 事件重放未实现；Agent 无空闲回收

## reko

- 目标：按 concept（`user:<id>` / `group:<id>`）维护 claim 永久记忆
- `RekoEvent(Event)`：携带触发消息、`concepts` 白名单、回合结束时的 memory 快照
  （含 tool_calls / 工具结果）；不落事件日志、不重放
- `MessageHandler` 回合后 `emit(RekoEvent)`；`RekoHandler` 每事件运行一次子代理
- 子代理：`_build_prompt`（触发消息 + concepts + memory）→
  工具（`search_claims` / `list_claims` / `commit_claim` / `search_history`）→
  `Agent(system prompt, max_steps=48)`
- `AliasRegistry`：`C1` / `C2` 会话内别名；id 不进入模型边界
- `commit_claim`：校验 concept / confidence；精确 hash 合并并保留 `first_seen`；
  `supersedes` 按别名把旧 claim 置为 `superseded` 并写 `superseded_by`
- 已知待办：
  - 读路径未过滤 `status`，superseded claim 仍会被检索
  - claim 写入跨会话未串行化
  - superseded claim 的淘汰（按时间 / 链长）暂缓，预计是 Cron 任务

## 其他决策

- 旧 `app/log` 移到 `app/agent/log`；`app/polisher` 一度下沉 core 后删除
- 发送工具名统一为 `send_message`（单数），prompt 同步
- `always_remember` 恢复为会话级，调用点在 `AgentManager._create`
- 历史 `get()` 已从 AgentManager 移除，统一走 `acquire`
