# markdown.py (bot.utils) 提供加载 markdown 文本文件的工具

from pathlib import Path


def load_markdown(path: str | Path) -> str:
    """
    读取一个 markdown 文件，校验存在且非空。

    Args:
        path: markdown 文件路径

    Returns:
        去除首尾空白后的正文

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: 不是 .md 文件，或文件内容为空
    """

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"缺少 markdown 文件：{path}")

    if path.suffix.lower() != ".md":
        raise ValueError(f"不是 markdown 文件：{path}")

    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"markdown 文件为空：{path}")

    return text
