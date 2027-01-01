# 提案：thinking 剩余 3s 时额外发送 Atmosphere StructuredReq

## 目标

thinking 倒计时只剩 3s 时，额外并发发一次 `StructuredReq`，截获 `Atmosphere`
要求的字段（`answer_to` / `demand` / `emotion`）。跨阶段传值用 `_run` 内的
局部 `ctx` 对象，`C2CAgent` 本身不保存任务或结果。

## 设计要点

- **Atmosphere 改为 pydantic `BaseModel`**：`StructuredReq.schema` 要求
  `type[BaseModel]`，字段用 `Field(description=...)` 承载原 docstring 提示。
- **TurnContext**：dataclass，本轮回合的跨阶段上下文，由 `_run` 每轮创建，
  依次传给 `_thinking(ctx)` / `_managing(msgs, ctx)`；当前承载
  `atmosphere_task: asyncio.Task[Atmosphere] | None`，后续其它跨阶段临时值
  也放这里，不落到 Agent 字段上。
- **触发时机**：`_thinking(ctx)` 单步判断剩余时间：
  - `remaining > 3`：只等到「新消息到达或距到期还有 3s」（`timeout = remaining - 3`）；
  - `0 < remaining <= 3` 且本轮未请求过：把
    `ctx.atmosphere_task = asyncio.create_task(self._extract_atmosphere())`，
    然后继续等新消息/到期。
  - 新消息触发 `_reset_deadline()` 时复位 `_atmosphere_requested`，于是下一次
    3s 窗口再触发一次，覆盖 `ctx.atmosphere_task`（旧的放进 `ctx.retired`
    或直接在覆盖前 cancel，提案选覆盖前 cancel 旧的）。
- **传参**：`_run` 把 `ctx` 传给 `_managing`，由 managing 决定 await 取结果
  （失败记日志得到 `None`）；`Atmosphere` 留在 `ctx` 里，不写入 Agent。
- **清理**：`_run` 的 `finally` 里若 `ctx.atmosphere_task` 仍 pending 则
  `cancel()`；`close()` 取消 runner 时一并收尾。
- **LLM**：`self._agent.llm` 实际为 DeepSeek（满足 `StructuredLLM`），用
  `cast(StructuredLLM, ...)` 调 `send_structured(llm, req)`，经
  `asyncio.to_thread` 在后台线程执行。

## 实现

```python
# --- Atomosphere System --- #

class Atmosphere(BaseModel):
    """thinking 末尾额外截获的会话氛围"""

    answer_to: str = Field(description="Agent 正要回应什么样的意图？")
    demand: str = Field(description="Agent 自身可能会有什么诉求？")
    emotion: str = Field(description="对话双方目前的情绪状态怎么样？")


_ATMOSPHERE_SYSTEM_PROMPT = """
你（assistant）正在观察一场对话进行中的氛围。

请根据当前对话记录，填写以下字段：

- answer_to: Agent 正要回应什么样的意图？
- demand: Agent 自身可能会有什么诉求？
- emotion: 对话双方目前的情绪状态怎么样？

规则：

1. 只根据对话记录推断，不要编造不存在的信息
2. 每个字段用一句简短的话概括
3. 禁止使用 Markdown
"""


@dataclass
class TurnContext:
    """一次回合内跨阶段传递的临时上下文"""

    atmosphere_task: asyncio.Task[Atmosphere] | None = None
```

```python
class C2CAgent(ChatAgent):

    def __init__(self, agent: Agent, *, chat_id: str, client: httpx.AsyncClient,
                 url: str, polishers: list[Polisher]) -> None:
        ...
        self._deadline: float = 0.0
        self._atmosphere_requested: bool = False

    # --- Template --- #

    async def _run(self) -> None:
        """主循环"""
        while True:
            await self._wakeup.wait()
            self._wakeup.clear()
            cancelled = False
            ctx = TurnContext()
            try:
                while not self._thinking_done():
                    await self._thinking(ctx)

                # 锁定消费区间
                end = len(self._inbox)
                msgs = list(self._inbox)

                await self._settle("managing")
                reply = await self._managing(msgs, ctx)
                self._consume(end)
                if not reply:
                    continue

                await self._settle("speaking")
                await self._speaking(reply)

            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception:
                log.exception("failed to handle turn for c2c:%s", self._chat_id)
            finally:
                task = ctx.atmosphere_task
                if task is not None and not task.done():
                    task.cancel()
                await self._settle("idle")
                if not cancelled and self._has_pending():
                    await self._wake()

    # --- Thinking --- #

    def _reset_deadline(self) -> None:
        """重新计算 thinking 的倒计时截止时刻，并复位 3s 请求标志"""
        n = len(self._inbox)
        tn = min(9+n, 15)
        tr = random.uniform(0, 5)
        self._deadline = asyncio.get_running_loop().time() + tn + tr
        self._atmosphere_requested = False

    async def _thinking(self, ctx: TurnContext) -> None:
        """thinking 状态的循环体：等待新消息 / 3s 窗口 / 到期"""
        remaining = self._deadline - asyncio.get_running_loop().time()

        if remaining <= 0:
            return
        if remaining <= 3:
            if not self._atmosphere_requested:
                self._atmosphere_requested = True
                if (old := ctx.atmosphere_task) is not None and not old.done():
                    old.cancel()
                ctx.atmosphere_task = asyncio.create_task(
                    self._extract_atmosphere()
                )
            timeout = remaining
        else:
            timeout = remaining - 3

        try:
            await asyncio.wait_for(self._arrived.wait(), timeout=timeout)
            self._arrived.clear()
        except TimeoutError:
            pass

    async def _extract_atmosphere(self) -> Atmosphere:
        """发送 StructuredReq，截获 Atmosphere 字段"""
        msgs = list(self._inbox)
        scene = "\n".join(msg.format() for msg in msgs) or "(None)"
        req: StructuredReq[Atmosphere] = {
            "messages": [
                SystemMessage(_ATMOSPHERE_SYSTEM_PROMPT),
                UserMessage(f"[当前对话记录]\n{scene}"),
            ],
            "schema": Atmosphere,
        }
        llm = cast(StructuredLLM, self._agent.llm)
        return await asyncio.to_thread(send_structured, llm, req)

    # --- Managing --- #

    async def _managing(
        self,
        msgs: list[QQUserMessage],
        ctx: TurnContext,
    ) -> str:
        """managing 状态对应的处理流程"""
        atmosphere: Atmosphere | None = None
        task = ctx.atmosphere_task
        if task is not None:
            try:
                atmosphere = await task
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception(
                    "failed to extract atmosphere for c2c:%s", self._chat_id
                )

        _appending = cast(list[BaseMessage], msgs[:-1])
        self._agent.get_memory().append(_appending)
        return await asyncio.to_thread(self._agent.invoke, msgs[-1])
```

## 待确认

- StructuredReq 的输入用当前 inbox 消息（提案）还是 `agent.memory.render()`
  全量历史；
- `atmosphere` 提取任务可能晚于 thinking 到期才完成，managing 里 `await` 会
  把它等完（受 LLM 延迟影响）；若不想阻塞 managing，需改为"不等待/带超时"；
- `atmosphere` 目前只是拿到，尚未喂给 `invoke` 或 polisher，具体消费方待定；
- 被覆盖/取消的旧 task 是否需要 await 回收，提案仅 `cancel()`。
