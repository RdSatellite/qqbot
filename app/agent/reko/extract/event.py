# event.py (app.agent.reko.extract.event) 定义 reko 抽取事件的输入

import time
from copy import deepcopy
from dataclasses import dataclass

from sgllm.message import BaseMessage

from app.event import Event, EventType, Key
from core.message import QQUserMessage
from core.reko.aliases import AliasTable, AliasType


MEMORY_LIMIT = 64  # 子代理记忆窗口


@dataclass(frozen=True)
class RekoExtractEvent(Event):
    """
    RekoExtractEvent 代表 Reko 模块的 Claim 抽取事件。

    将对 Agent 的实时记忆进行总结并尝试抽取 claims。
    """

    chat_scope: str
    chat_id: str
    memory: tuple[BaseMessage, ...]

    aliases: AliasTable[str]
    concept_aliases: tuple[str, ...]
    chat_alias: str | None | None

    # --- Impl Event --- #

    @property
    def at(self) -> float:
        return time.time()

    @property
    def key(self) -> Key:
        return "reko_extract"   # 全局单 key，避免 claims table 的并发写

    @property
    def concepts(self) -> tuple[str, ...]:
        """对话中出现过的 concept: 即窗口内所有用户，以及 group"""

        users = dict.fromkeys(
            message.user_id
            for message in self.memory
            if isinstance(message, QQUserMessage) and message.user_id
        )

        concepts = [f"user:{user_id}" for user_id in users]
        if self.chat_scope == "group":
            concepts.append(f"group:{self.chat_id}")

        return tuple(concepts)

    @classmethod
    def event_type(cls) -> EventType:
        return "reko_extract"

    # --- Aliases --- #

    @property
    def concepts(self) -> tuple[str, ...]:
        return self.concept_aliases

    def concept_of(self, alias: str) -> str:
        if alias == "me":   # agent 自指
            return "me" 
        return self.aliases.resolve(alias)


def build_reko_extract_event(
    chat_scope: str,
    chat_id: str,
    memory: list[BaseMessage]
) -> RekoExtractEvent:
    """构建 RekoExtractEvent"""

    # 通过 deepcopy 获得快照，隔离原始对象
    snapshot = deepcopy(memory[-MEMORY_LIMIT:])

    aliases: AliasTable[str] = AliasTable()
    seen: dict[str, str] = {}
    concept_aliases: list[str] = ["me"]

    for message in snapshot:
        if not isinstance(message, QQUserMessage) or not message.user_id:
            continue

        # 初始化 AliasTable
        user_id = message.user_id
        alias = seen.get(user_id)
        if alias is None:
            key = aliases.put(AliasType.USER, f"user:{user_id}")    # 仅作为 str 对象
            alias = aliases.alias(key)
            seen[user_id] = alias
            concept_aliases.append(alias)

        # 替换 user_id，此后，format() 中只渲染 alias
        message.user_id = alias

    if chat_scope == "group":
        key = aliases.put(AliasType.GROUP, f"group:{chat_id}")
        chat_alias = aliases.alias(key)
        concept_aliases.append(chat_alias)
    else:
        chat_alias = None    # 私聊对话 (c2c) 没有单独记录意义，设为None

    return RekoExtractEvent(
        chat_scope=chat_scope,
        chat_id=chat_id,
        memory=tuple(snapshot),
        aliases=aliases,
        concept_aliases=tuple(concept_aliases),
        chat_alias=chat_alias,
    )
