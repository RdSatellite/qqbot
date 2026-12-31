# __main__.py (bot) 启动 bot FastAPI 服务

import logging

import uvicorn

from bot.server.config import load_config
from bot.server.app import create_app


log = logging.getLogger("qqbot")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
    )

    config = load_config()
    uvicorn.run(create_app(), host=config.host, port=config.port)


if __name__ == "__main__":
    main()
