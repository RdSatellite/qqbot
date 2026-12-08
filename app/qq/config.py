# config.py (qq.config) 读取并校验 QQ 机器人配置

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


# 即项目根目录下的 .env
_DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True)
class QQConfig:
    """QQ 连接所需的配置。"""

    app_id: str
    app_secret: str


def load_config(env_file: Optional[Path] = None) -> QQConfig:
    """
    从项目根目录加载 `.env`，返回 QQ 配置。

    Args:
        env_file: 指定的配置文件，默认即项目根目录的 `.env`
    
    Raises:
        RuntimeError: 如果 `APP_ID` / `APP_SECRET` 缺失或为空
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

    return QQConfig(app_id=app_id, app_secret=app_secret)

