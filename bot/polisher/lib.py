# lib.py (bot.polisher) 提供 Polisher 流水线的串联执行

from .base import PolishContext, Polisher


def polish(
    texts: list[str],
    ctx: PolishContext,
    polishers: list[Polisher],
) -> list[str]:
    """按顺序执行 Polisher 链；任一阶段清空结果则整体返回空"""

    result = texts
    for polisher in polishers:
        result = polisher.polish(result, ctx)
        if not result:
            return []

    return result
