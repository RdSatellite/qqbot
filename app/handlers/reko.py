# reko.py (app.handlers.reko) 定义 reko 事件的处理器

import asyncio
import logging

from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool import ToolCallLLM

from app.agent.reko import (
    RekoExtractEvent,
    build_prompt,
    get_reko_extract_subagent,
)
from app.event import EventHandler
from app.store import LanceDBStore


log = logging.getLogger("qqbot.handler.reko")


class RekoHandler(EventHandler[RekoExtractEvent]):
    """RekoHandler 处理 Reko Event"""

    def __init__(
        self,
        store: LanceDBStore,
        embed: BaseEmbeddingFunction,
        llm: ToolCallLLM,
    ) -> None:
        self._store = store
        self._embed = embed
        self._llm = llm

    @classmethod
    def event_cls(cls) -> type[RekoExtractEvent]:
        return RekoExtractEvent

    # --- Impl EventHandler --- #

    async def handle(self, event: RekoExtractEvent) -> None:
        try:
            await asyncio.to_thread(self._process, event)
        except Exception:
            # reko event 的重要性不高，失败即丢弃
            log.exception(
                "Reko process failed for %s:%s",
                event.chat_scope,
                event.chat_id,
            )

    # --- Process --- #

    def _process(self, event: RekoExtractEvent) -> None:
        """同步执行一次 reko 抽取"""

        agent = get_reko_extract_subagent(self._llm, self._store, self._embed, event)
        answer = agent.invoke(build_prompt(event))

        log.info(
            "Reko task done, reporting for %s:%s: %s",
            event.chat_scope,
            event.chat_id,
            answer,
        )

        # 副作用已由工具写入 reko_claims，无需额外处理
