# __main__.py (qq.server) 启动 qq FastAPI 服务

import logging

import uvicorn

from qq.server.config import load_config
from qq.server.app import create_app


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