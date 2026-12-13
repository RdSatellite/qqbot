# aliases.py (core.reko.aliases) 提供会话别名功能

from enum import StrEnum
from typing import Any, Mapping, Iterator


class AliasType(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    GROUP = "group"

type AliasKey = tuple[AliasType, int]


class UnknownAlias(ValueError):
    """Alias格式非法，或者未登记"""


_ALIAS_TO_PREFIX = {
    AliasType.USER: "U",
    AliasType.ASSISTANT: "A",
    AliasType.GROUP: "G",
}

_PREFIX_TO_ALIAS = {prefix: t for t, prefix in _ALIAS_TO_PREFIX.items()}


def alias_of(t: AliasType, idx: int) -> str:
    return f"{_ALIAS_TO_PREFIX[t]}{idx}"

def parse_alias(alias: str) -> AliasKey:
    """解析 alias"""

    if len(alias) < 2:
        raise UnknownAlias(f"Alias {alias!r} too short.")

    t = _PREFIX_TO_ALIAS.get(alias[0])
    if t is None:
        raise UnknownAlias(f"Unknown alias type {alias[0]!r}")

    try:
        idx = int(alias[1:])
    except ValueError:
        raise UnknownAlias(f"Unknown alias {alias!r}") from None

    return (t, idx)


class AliasTable[T](Mapping[AliasKey, T]):
    """AliasTable 是为会话概念管理临时别名的别名表"""

    def __init__(self) -> None:
        self._data: dict[AliasKey, T] = {}
        self._counters: dict[AliasType, int] = {}

    # --- Override Mapping --- #

    def __getitem__(self, key) -> T:
        return self._data[key]

    def __iter__(self) -> Iterator[AliasKey]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    # --- Apis --- #

    def put(self, alias_type: AliasType, obj: T) -> AliasKey:
        """登录 obj，返回键"""

        idx = self._counters.get(alias_type, 0) + 1
        self._counters[alias_type] = idx    

        key = (alias_type, idx)
        self._data[key] = obj

        return key

    def resolve(self, alias: str) -> T:
        """根据 alias 解析原始对象"""

        key = parse_alias(alias)
        try:
            return self._data[key]
        except KeyError:
            raise UnknownAlias(
                f"Alias {alias!r} is not registered"
            ) from None

    def aliases(self) -> tuple[str, ...]:
        return tuple(alias_of(*key) for key in self._data)

    def alias(self, key: AliasKey) -> str:
        return alias_of(*key)
