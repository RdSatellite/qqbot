# aliases.py (core.reko.aliases) 提供会话别名功能

from typing import Any


class AliasRegistry:
    """一次子代理运行内的别名表"""

    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._objects: dict[str, Any] = {}

    def put(self, prefix: str, obj: Any) -> str:
        """分配并记录一个别名"""

        index = self._counters.get(prefix, 0) + 1
        self._counters[prefix] = index

        alias = f"{prefix}{index}"
        self._objects[alias] = obj

        return alias

    def resolve(self, alias: str) -> Any | None:
        return self._objects.get(alias)

    def aliases(self) -> str:
        return ", ".join(self._objects) or "(Empty)"
