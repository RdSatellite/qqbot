# tools.py (app.agent.reko.cache.tools) 定义 concept cache 相关的 Agent 工具

import copy
from dataclasses import dataclass, field
from typing import Any

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import BeforeRound, Hook
from sgllm.llm.tool.provider.openai import OpenAIFunction
from sgllm.message import BaseMessage

from core.message import QQUserMessage

from .concept import RekoConceptCache


@dataclass
class WhoIsTool(OpenAIFunction):
    """WhoIsTool 是根据 username 查询 concept cache 的工具"""

    cache: RekoConceptCache | None = field(
        default=None, repr=False, compare=False
    )
    _mapping: dict[str, set[str]] = field(
        default_factory=dict, repr=False, compare=False
    )   # map[username, userid]

    # --- Deepcopy --- # 

    def __deepcopy__(self, memo: dict[int, Any]) -> "WhoIsTool":
        """浅拷贝：cache 与 _mapping 共享，避免复制 store/llm 客户端。"""

        return copy.copy(self)

    # --- Override Function --- #

    def __call__(self, args: dict[str, Any]) -> str:
        if self.cache is None:
            raise RuntimeError("ConceptCache is not available, contact maintainer.")

        name = str(args["concept"]).strip()
        ids = sorted(self._mapping.get(name, ()))

        if not ids:
            known = ", ".join(sorted(self._mapping)) or "None"
            return f"username {name!r} not found, currently known: {known}"

        blocks = []
        for user_id in ids:
            concept = f"user:{user_id}"
            try:
                concept_cache = self.cache.get_by_concept(concept)
            except KeyError:
                blocks.append(f"{concept}\n (Oops, we don't know anything about him yet!)")
            else:
                blocks.append(f"{concept}\n{concept_cache}")

        return f"{name}:\n\n" + "\n\n---\n\n".join(blocks)

    # --- Memory --- #

    def read_history(self, history: list[BaseMessage]) -> None:
        """从 history 中计算 username -> user_id 的映射"""

        for message in history:
            if not isinstance(message, QQUserMessage):
                continue
            if message.user_name and message.user_id:
                self._mapping.setdefault(message.user_name, set()).add(
                    message.user_id
                )


def make_who_is_tool(cache: RekoConceptCache) -> WhoIsTool:
    """构造 WhoIsTool"""

    def schema(concept: str) -> str:
        raise RuntimeError("WhoIsTool executes through __call__")

    tool = WhoIsTool.from_callable(
        schema,
        tool_description=(
            "想起某个概念的基本信息"
            "通过消息列表中可见的 username 查询"
            "如果发现自己不知道对方是谁，就调用这个工具 ^_^"
        ),
        param_descriptions={
            "concept": "要查询对象的用户名",
        },
        tool_name="who_is",
    )
    tool.cache = cache
    return tool


def get_who_is_hooks() -> list[Hook]:
    """构造从 loop history 同步 username 映射的 Hook"""

    def sync_names(ctx: ReactContext) -> None:
        for tool in ctx.tools:
            if isinstance(tool, WhoIsTool):
                tool.read_history(ctx.history)

    hook = BeforeRound(sync_names)
    hook.set_priority(0)    # MemorySync.init_ctx 为 BeforeRound(-1)
    return [hook]
