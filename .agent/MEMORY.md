# qqbot — 项目记忆

## 项目

QQ 聊天机器人。接入层使用 `qqbot_agent_sdk`，Agent 运行时使用本地 `sgllm`
（`D:\Repos\github.com\MyLLMTools`，可编辑安装），LLM 为 DeepSeek，嵌入为 DashScope。

目标：以事件为中心的聊天 Agent，具备两类长期记忆：

- `history_messages`：对话事实（user / assistant）
- `reko_claims`：按 concept（`user:<id>` / `group:<id>`）组织的长期 claim 记忆

## 架构速览

- `app/event`：`Event` / `EventType` / `EventHandler` / `Inbox` / `EventDispatcher`。
  Inbox 按 `at` 排序并等待到点；Dispatcher 每个 key 一个 worker，会话内串行。
- `app/application.py`：组装根与生命周期。`submit` 持久化事件，`emit` 只入队。
- `app/handlers`：`MessageHandler`（回合编排、emit RekoEvent）、`RekoHandler`（reko 抽取子代理）。
- `app/agent/reko`：`RekoEvent`（易失事件，全局单 key 串行）、`extract`（抽取工具）、
  `fetch`（ChatAgent 的 `reko` 工具，Limit=3/回合）、`prompt`、`claim`、`aliases`。
- `app/agent`：`AgentManager`（每会话 Agent，ChatInfo + ContextArgs 注入）、
  `polisher`、`log`、`system`、`reko`。
- `app/store`：LanceDB（`history_messages`、`reko_claims`）、SQLite
  `event_logger`（事件日志 + snapshot）。
- `app/qq/send`：Outbox + Sender；发送成功后写入 MemoryStore。
- `core`：`conn`（qqbot-sdk 契约/适配）、`tool`（Lock、ctx_args）。

## 约定

- coop 协作：`!try` 只写 `.agent/ref.md`；`!check` 只报告；`!do` 实现 TODO；
  未经指令不直接修改源码。
- `lib.py` 是包的对外导出面；包内文件不得引用它；内容最终并入 `__init__.py`。
- 运行期会话信息通过 `ReactContext.extra["chat_info"]` + ContextArgs 注入；
  工具不持有会话参数。
- 事件分两类：`MessageEvent`（持久化、可重放）；`RekoEvent`（易失、不落盘、不重放）。
- history 是事实层；reko_claims 是可重建的派生索引。
- 重构期间不运行验证（用户要求），定稿后统一验证。

## 进度文件

- `progress/2026-12-06-foundation.md` — 事件系统、Application、handlers、
  AgentManager、存储与 reko 的建立过程与已知问题
- `progress/2026-12-06-reko-gc.md` — 未来 claims GC 的策略猜想
  （按时间/链长淘汰、需要的字段与并发前提）；暂缓
- `progress/2026-12-06-reko-integration.md` — Reko 集成：事件触发、抽取子代理、
  fetch 工具、单 key 串行与已知问题
