# __main__.py (phrase) 启动 Phrase 管理界面的 Flask 服务

import os
from pathlib import Path

from dotenv import load_dotenv
from sgllm.embed.dashscope import DashScopeEmbeddingFunction
from sgllm.llm.provider.deepseek import DeepSeek
from sgllm.store.provider.lancedb import LanceDBStore

from phrase.gui import create_app
from phrase.store import ensure_phrases_table


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 5000


def main() -> None:
    load_dotenv(_PROJECT_ROOT / ".env", override=True)

    api_key = os.getenv("DASHSCOPE_EMBED_API_KEY", "").strip()
    base_url = os.getenv("DASHSCOPE_EMBED_BASE_URL", "").strip()
    if not api_key or not base_url:
        raise RuntimeError("缺少 DASHSCOPE_EMBED_API_KEY / DASHSCOPE_EMBED_BASE_URL")

    deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not deepseek_key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY")

    embed = DashScopeEmbeddingFunction.default(api_key, base_url)
    llm = DeepSeek(api_key=deepseek_key)
    store = LanceDBStore.default(_PROJECT_ROOT)
    ensure_phrases_table(store)

    host = os.getenv("PHRASE_GUI_HOST", "").strip() or _DEFAULT_HOST
    port = int(os.getenv("PHRASE_GUI_PORT", "").strip() or _DEFAULT_PORT)

    app = create_app(store, embed, llm)
    app.run(host=host, port=port)


if __name__ == "__main__":
    main()
