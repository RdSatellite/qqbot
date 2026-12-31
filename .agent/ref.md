# 提案：把 app 拆成 qq 与 bot 两个独立服务

## 目标

边界划分，两个可独立启动、独立演化的服务：

1. **qq 服务**：持有 QQ 凭证与长连接，负责「监听消息」与「执行发送请求」。
   不理解会话内容，不做决策，不持久化知识。
2. **bot 服务**：收到消息后决定要发送什么，维护本地知识（历史消息、reko
   claims 等），把发送意图作为请求交给 qq 服务。

两者只通过显式的进程间协议通信，不共享进程内对象、不共享数据库。

---

## 边界原则

- **传输与语义分离**：`qqbot_agent_sdk`、`core/conn`、重连/心跳/session 全归 qq；
  LLM、Agent、Polisher、LanceDB、EventLogger 全归 bot。
- **知识只属于 bot**：`history_messages` 的写入由 bot 在「决定发送」时完成，
  不再由 Sender 在发送成功后写入（当前 `app/qq/send/sender.py` 里
  `persist_assistant` 是跨边界的耦合点，需要移出）。
- **qq 只认识传输层结构**：`chat_scope / chat_id / content / reply_to / message_id`
  这些 QQ 语义字段可以出现在协议里，但 bot 的 `BaseMessage`、ReactContext 等
  类型不得出现在 qq 服务。
- **协议是唯一跨服务依赖**：放在独立的共享包里，双方都只依赖它。

---

## 目录划分

```text
app/
  contracts/              # 共享协议（仅数据结构与接口，无逻辑、无第三方依赖）
    __init__.py
    inbound.py            # InboundMessage（QQ 事件 → bot）
    outbound.py           # SendRequest / SendResult（bot → qq）
  qq/                     # 服务 1：QQ 接入层
    __init__.py
    main.py               # qq 服务入口
    config.py             # APP_ID / APP_SECRET / 监听地址
    connection.py         # create_connection / open_connection（基于 core/conn）
    inbound.py            # EventParser -> InboundMessage，推送给 bot
    outbound.py           # 接收 SendRequest，调用 conn.send_text
    server.py             # 本地 HTTP 服务（POST /send）
  bot/                    # 服务 2：机器人核心
    __init__.py
    main.py               # bot 服务入口
    config.py             # DEEPSEEK / DASHSCOPE / 监听地址 / qq 服务地址
    server.py             # 本地 HTTP 服务（POST /inbound）
    application.py        # 原 app/application.py（事件循环与生命周期）
    event/                # 事件系统（Inbox / Dispatcher / Event 类型）
    handlers/             # MessageHandler / RekoHandler / WaitHandler
    agent/                # AgentManager、ChatAgent、System 等
    polisher/             # 原 app/polisher/
    chat/                 # 原 app/chat/（binding、lib、time）
    store/                # 原 app/store/（LanceDB、EventLogger）
    tools/                # send / recall / remember 等 Function Tool
core/
  conn/                   # 仍归 qq 使用的 SDK 适配（也可后续并入 app/qq）
  message/                # 归 bot（QQUserMessage 是 bot 侧的对话消息类型）
  agent/                  # 归 bot（sleep / wait）
  async/                  # 通用工具，两者均可使用
```

可选：根目录保留 `main.py` 作为「按参数启动某个服务」的薄入口，或直接删除，
改由 `python -m app.qq.main` / `python -m app.bot.main` 启动。

---

## 共享契约（`app/contracts/`）

建议用 Pydantic（bot 侧已有依赖）或 `dataclass` + `asdict` 定义，JSON 传输。

```python
# inbound.py — QQ 服务推给 bot 的一条入站消息
@dataclass(frozen=True)
class InboundMessage:
    event_type: str          # 原始 QQ 事件类型，如 C2C_MESSAGE_CREATE
    chat_scope: str          # c2c | group | guild
    chat_id: str
    user_id: str
    user_name: str           # speaker_of 的结果
    content: str             # 清理后的文本（@ 已去除）
    message_id: str
    at: float                # 秒级时间戳
```

```python
# outbound.py — bot 请求 QQ 服务发送的一条消息
@dataclass(frozen=True)
class SendRequest:
    chat_type: str           # c2c | group | guild（即 chat_scope）
    chat_id: str
    content: str
    reply_to: str | None = None
    request_id: str = ""     # 用于幂等/日志关联
    at: float = 0.0          # bot 侧安排的发送时间（排序用）

@dataclass(frozen=True)
class SendResult:
    request_id: str
    ok: bool
    error: str | None = None
```

协议里不出现 `BaseMessage`、`Outbox`、`LanceDBStore`、`ReactContext` 等任何
单侧类型。

---

## 传输方式

推荐 **本机 HTTP（`httpx.AsyncClient`，已有依赖）**，两端各监听一个仅
`127.0.0.1` 的端口，JSON body：

| 方向 | 端点 | 请求 | 响应 |
| --- | --- | --- | --- |
| qq → bot | `POST http://127.0.0.1:<bot_port>/inbound` | `InboundMessage` | `202` 受理（不等待处理结果） |
| bot → qq | `POST http://127.0.0.1:<qq_port>/send` | `SendRequest` | `SendResult` |

备选方案（实现前可再定）：

- **单向持久队列 / SQLite 表**：入站写 `inbound` 表、出站写 `outbound` 表，
  两端轮询。优点是 qq 重启不丢消息、天然可重放；缺点是增加延迟与轮询代码，
  且与 bot 现有 EventLogger 的「持久化事件」职责重叠，需要先决定事件日志归谁。
- **本机 WebSocket / TCP NDJSON 双向长连接**：只有一个连接、延迟低；但要自己
  处理断线重连、背压与重发。

本提案先按 HTTP 方向写，队列方案作为后续增强点：如果 bot 不可达，qq 侧记录
错误并丢弃（或先做简单内存重试），不阻塞 QQ 长连接回调。

---

## 两个服务的职责

### qq 服务

- 启动：读取 `APP_ID` / `APP_SECRET`，创建连接并打开 WebSocket。
- 入站：`on_message` 中 `EventParser.parse` → 过滤（空内容、非可发送 scope）
  → 构造 `InboundMessage` → `POST` 给 bot。回调里不做任何 LLM/存储操作。
- 出站：`POST /send` 收到 `SendRequest` → 入内存 `Outbox`（按 `at` 排序）→
  `Sender` 取出后调用 `conn.send_text` → 返回 `SendResult`。
  发送结果只写日志，不写任何数据库。
- 失败：发送异常记录日志并返回 `ok=false`；bot 自行决定是否重试。

### bot 服务

- 启动：初始化 LLM、embedding、LanceDB、EventLogger、AgentManager，启动
  事件循环。
- 入站：`POST /inbound` 把 `InboundMessage` 转成 bot 内部的 `MessageEvent`
  （或直接投递），立即返回 `202`；处理在事件循环中异步进行。
- 决策：运行原有的 handlers / Agent / Polisher 流程，产出 `list[str]` 消息。
- 出站：通过一个仅依赖 `app.contracts` 的 `SenderClient`（HTTP 客户端）逐条
  `POST /send`；**成功后在 bot 侧持久化** `persist_assistant` 到
  `history_messages`。`SendMessagesTool` 只向 bot 内部的队列/客户端提交
  `SendRequest`，不再引用 `app.qq.send.Outbox`。
- 知识：`history_messages`、`reko_claims`、concept cache 等全部在 bot 服务内，
  与 qq 服务无共享存储。

---

## 数据流

```text
QQ 平台 ──WS──▶ qq 服务 ──POST /inbound──▶ bot 服务 ──▶ 事件循环/Agent/Polisher
                     ▲                                        │
                     └────── POST /send (SendRequest) ────────┘
                                 │
                     bot 发送成功后写 history_messages
```

---

## 现有代码迁移映射

| 现有位置 | 去向 | 说明 |
| --- | --- | --- |
| `main.py`（当前 Echo 版） | `app/qq/main.py` | Echo 逻辑替换为「推送 bot」，作为 qq 服务骨架 |
| `app/qq/connection.py` | `app/qq/connection.py` | 不变 |
| `app/qq/config.py` | `app/qq/config.py` | 保留 QQ 凭证加载 |
| `app/qq/utils.py` (`speaker_of`) | `app/qq/utils.py` | 在 qq 侧解析昵称，填入 `InboundMessage.user_name` |
| `app/qq/send/outbox.py` | `app/qq/outbox.py` | 不变（qq 内部） |
| `app/qq/send/sender.py` | `app/qq/sender.py` | 去掉 `store` / `embed` / `persist_assistant`，只负责发送 |
| `app/qq/send/message.py` | `app/contracts/outbound.py` | `OutboundMessage` 与 `SendRequest` 合并 |
| `app/qq/send/tool.py` | `app/bot/tools/send.py` | LLM 工具归 bot；改为向 bot 侧出站队列提交 `SendRequest` |
| `app/qq/send/__init__.py` | 拆分 | 包导出随职责拆开 |
| `app/chat/` | `app/bot/chat/` | bot 内部上下文绑定 |
| `app/polisher/` | `app/bot/polisher/` | 不变 |
| `app/store/` | `app/bot/store/` | 仅 bot 使用 |
| `app/simulate/` | `app/bot/simulate/`（待定） | 看模拟对象是 QQ 还是 bot |
| `app/application.py` | `app/bot/application.py` | 去掉对 `app.qq.send.Sender` 的直接依赖，改为 bot 的 `SenderClient` |
| `app/event.py` 等（当前工作区缺失） | `app/bot/event/` | 按现有设计恢复 |
| `app/handlers/`（当前工作区缺失） | `app/bot/handlers/` | 同上 |
| `core/conn/` | 保持在 `core/`，仅 qq 依赖 | 若想彻底隔离，后续可并入 `app/qq/conn/` |
| `core/message/` | `app/bot/message/` | 或保留在 core，仅 bot 依赖 |
| `app/contracts/` | 新增 | 共享协议 |

---

## 配置

- qq 服务：`.env` 中 `APP_ID` / `APP_SECRET`，新增 `QQ_SERVICE_PORT`、
  `BOT_INBOUND_URL`（默认 `http://127.0.0.1:<bot_port>/inbound`）。
- bot 服务：`DEEPSEEK_API_KEY`、`DASHSCOPE_EMBED_*`，新增 `BOT_SERVICE_PORT`、
  `QQ_SEND_URL`（默认 `http://127.0.0.1:<qq_port>/send`）。
- 两个 config 分开定义，互不读取对方的必需环境变量。

---

## 待确认

1. 传输方式：本机 HTTP（推荐）、SQLite 持久队列，还是 TCP NDJSON？
2. 入站是否要求不丢/可重放（若要，qq 侧需要本地缓冲或持久队列）？
3. 是否保留根 `main.py` 作为双服务启动器，还是直接 `python -m app.qq.main`
   和 `python -m app.bot.main`？
4. `app/event`、`app/handlers`、`app/store/sqlite` 在当前工作区已删除，重构
   后是恢复到 `app/bot/` 还是沿用新结构，需要先定。
5. 发送成功后的 `history_messages` 落库：是否接受「bot 在发出请求前就先记录
   意图，失败时标记」的方案，以保证顺序与幂等？
