# config.py (bot.server.config) 读取并校验 bot 服务配置

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# 即项目根目录下的 .env
_DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_DEFAULT_HOST = "127.0.0.1"     # bot 服务默认监听地址
_DEFAULT_PORT = 8001            # bot 服务默认监听端口

_DEFAULT_QQ_HOST = "127.0.0.1"  # qq 服务默认地址
_DEFAULT_QQ_PORT = 8000         # qq 服务默认端口


def _parse_port(name: str, raw: str, default: int, path: Path) -> int:
    """解析端口号环境变量，非法时抛出 RuntimeError"""

    try:
        port = int(raw) if raw else default
    except ValueError:
        raise RuntimeError(
            f"{name} 不是合法的端口号：{raw!r}（位于 {path}）"
        ) from None

    if not 1 <= port <= 65535:
        raise RuntimeError(
            f"{name} 超出端口范围 1-65535：{port}（位于 {path}）"
        )

    return port


@dataclass(frozen=True)
class BotConfig:
    """bot 服务所需的配置。"""

    host: str
    port: int

    qq_host: str
    qq_port: int

    @property
    def qq_send_url(self) -> str:
        """qq 服务发送消息的地址"""
        return f"http://{self.qq_host}:{self.qq_port}/send"


def load_config(env_file: Path | None = None) -> BotConfig:
    """
    从项目根目录加载 `.env`，返回 bot 配置。

    Args:
        env_file: 指定的配置文件，默认即项目根目录的 `.env`

    Raises:
        RuntimeError: 如果 `BOT_PORT` / `QQ_PORT` 不是合法端口号
    """

    path = Path(env_file) if env_file is not None else _DEFAULT_ENV_FILE
    load_dotenv(path, override=True)

    host = os.getenv("BOT_HOST", "").strip() or _DEFAULT_HOST
    port = _parse_port(
        "BOT_PORT",
        os.getenv("BOT_PORT", "").strip(),
        _DEFAULT_PORT,
        path,
    )

    qq_host = os.getenv("QQ_HOST", "").strip() or _DEFAULT_QQ_HOST
    qq_port = _parse_port(
        "QQ_PORT",
        os.getenv("QQ_PORT", "").strip(),
        _DEFAULT_QQ_PORT,
        path,
    )

    return BotConfig(
        host=host,
        port=port,
        qq_host=qq_host,
        qq_port=qq_port,
    )
