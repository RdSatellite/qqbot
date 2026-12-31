# real_typing.py 根据字数计算模拟延迟时间

import re
import time


ENGLISH_WPM = 400
CHINESE_WPM = 200

_CJK_RE = re.compile(r"[一-鿿]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?")


def typing_seconds(text: str) -> float:
    """估算输入 `text` 所需时间（秒）。"""
    chinese_chars = len(_CJK_RE.findall(text))
    english_words = len(_WORD_RE.findall(_CJK_RE.sub(" ", text)))

    return chinese_chars * 60 / CHINESE_WPM + english_words * 60 / ENGLISH_WPM


def simulate_typing(text: str) -> float:
    """
    按真实打字速度模拟延迟。

    时长非正（空串、纯标点等）时不 sleep。
    """
    seconds = typing_seconds(text)
    if seconds > 0:
        time.sleep(seconds)
    return seconds
