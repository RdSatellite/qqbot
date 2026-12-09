# test_convey_api.py 用真实 DeepSeek API 观察 convey 的返回效果

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=True)

from sgllm.llm.provider.deepseek import DeepSeek
from sgllm.message import SystemMessage, UserMessage

from app.agent.chatbot.prompt import SYSTEM_PROMPT
from app.agent.chatbot.tools.convey import make_convey_tool


CASES = [
    ("casual", "在吗？今天好累。"),
    ("multi", "你觉得我该先学 Python 还是 Rust？顺便说下理由。"),
    ("no_reply", "好的，收到。"),
]


def main() -> None:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY is missing")

    llm = DeepSeek(api_key=api_key)
    tool = make_convey_tool(None)    # 本次只看模型返回，不会执行工具

    print("=== tool schema ===")
    print(json.dumps(tool.to_dict(), ensure_ascii=False, indent=2))

    for name, user_text in CASES:
        print(f"\n=== {name}: {user_text!r} ===")
        req = {
            "messages": [
                SystemMessage(SYSTEM_PROMPT),
                UserMessage(user_text),
            ],
            "tools": [tool],
        }

        try:
            decision = llm.decide_callings(req)
        except Exception as exc:
            print("API CALL FAILED:", type(exc).__name__, exc)
            continue

        print("content:", repr(decision.content))
        print("finish_reason:", decision.finish_reason)
        print("calls:", len(decision.calls))

        for call in decision.calls:
            print("  name:", call.name)
            print("  arguments:", call.arguments)
            try:
                parsed = json.loads(call.arguments)
            except json.JSONDecodeError as exc:
                print("  parse failed:", exc)
            else:
                print("  parsed:", json.dumps(parsed, ensure_ascii=False))


if __name__ == "__main__":
    main()
