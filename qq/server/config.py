# config.py (qq.server.config) 读取并校验 QQ 机器人配置

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# 即项目根目录下的 .env
_DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_DEFAULT_HOST = "127.0.0.1"     # qq 服务默认监听地址
_DEFAULT_PORT = 8000            # qq 服务默认监听端口

_DEFAULT_BOT_HOST = "127.0.0.1"  # bot 服务默认地址
_DEFAULT_BOT_PORT = 8001         # bot 服务默认端口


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
class QQConfig:
    """QQ 连接所需的配置。"""

    app_id: str
    app_secret: str

    host: str
    port: int

    bot_host: str
    bot_port: int

    @property
    def bot_recv_url(self) -> str:
        """bot 服务接收入站消息的地址"""
        return f"http://{self.bot_host}:{self.bot_port}/recv"


def load_config(env_file: Path | None = None) -> QQConfig:
    """
    从项目根目录加载 `.env`，返回 QQ 配置。

    Args:
        env_file: 指定的配置文件，默认即项目根目录的 `.env`

    Raises:
        RuntimeError: 如果 `APP_ID` / `APP_SECRET` 缺失或为空，
            或 `QQ_PORT` / `BOT_PORT` 不是合法端口号
    """

    path = Path(env_file) if env_file is not None else _DEFAULT_ENV_FILE
    load_dotenv(path, override=True)

    app_id = os.getenv("APP_ID", "").strip()
    app_secret = os.getenv("APP_SECRET", "").strip()

    if not app_id or not app_secret:
        raise RuntimeError(
            f"缺少 APP_ID / APP_SECRET：请在 {path} 中配置"
            "（可参考 .env.example）。"
        )

    host = os.getenv("QQ_HOST", "").strip() or _DEFAULT_HOST
    port = _parse_port(
        "QQ_PORT",
        os.getenv("QQ_PORT", "").strip(),
        _DEFAULT_PORT,
        path,
    )

    bot_host = os.getenv("BOT_HOST", "").strip() or _DEFAULT_BOT_HOST
    bot_port = _parse_port(
        "BOT_PORT",
        os.getenv("BOT_PORT", "").strip(),
        _DEFAULT_BOT_PORT,
        path,
    )

    return QQConfig(
        app_id=app_id,
        app_secret=app_secret,
        host=host,
        port=port,
        bot_host=bot_host,
        bot_port=bot_port,
    )
