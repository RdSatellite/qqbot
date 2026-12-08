# lock.py (core.tool.lock) 定义最初不可用、需要主动解锁的工具，
# 用于维持最初上下文的纯净

from typing import Protocol, runtime_checkable

from sgllm.llm.tool import Function


@runtime_checkable
class Lock[L: Function, U: Function](Protocol):
    """
    Lock 表示此工具能够被锁定。

    L / U 分别是锁定态与解锁态绑定的工具类型：
    - `locked_type()` 返回 `L` 的类
    - `unlocked_type()` 返回 `U` 的类

    除了实现 Lock 中所要求的各类特性外，应当在实现类的 __call__ 中实现切换逻辑。
    """

    is_locked: bool

    def unlock(self) -> None:
        """解除锁定"""
        ...

    @classmethod
    def locked_type(cls) -> type[L]:
        """锁定态关联的工具类"""
        ...

    @classmethod
    def unlocked_type(cls) -> type[U]:
        """解锁态关联的工具类"""
        ...
