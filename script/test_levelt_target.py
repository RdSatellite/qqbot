# test_levelt_target.py 临时脚本：用真实 API 观察 decide_target 的 StructuredReq 返回

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=True)

from sgllm.llm.provider.deepseek import DeepSeek

from app.agent.polisher.impls.levelt import LeveltPolisher


SELF_AWARENESS = (
    "你是在 QQ 上聊天的朋友，重视对方的感受，说话简洁自然；"
    "你记得与对方的一些共同话题。"
)

CONCEPTS = [
    "- nvk:\nnvk 是中国人，聊天偏好中文；最近在做 Polisher 系统，压力有点大。",
]

CASES = [
    (
        "casual",
        [
            "user: [2026-12-10 12:44:14] nvk: 在吗？今天好累。",
        ],
    ),
    (
        "multi",
        [
            "user: [2026-12-10 12:40:00] nvk: 你觉得我该先学 Python 还是 Rust？",
            "assistant: 先说说你学编程的目的？",
            "user: [2026-12-10 12:41:20] nvk: 想做点实际项目，也考虑以后找工作。",
        ],
    ),
    (
        "no_reply",
        [
            "assistant: 那我先去看看你上次说的那个问题。",
            "user: [2026-12-10 12:45:00] nvk: 好的，收到。",
        ],
    ),
]


def main() -> None:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY is missing")

    llm = DeepSeek(api_key=api_key)
    polisher = LeveltPolisher(
        llm=llm,
        cache=None,          # decide_target 不使用 cache
        system_prompt=SELF_AWARENESS,
    )

    for name, scene in CASES:
        print(f"\n=== {name} ===")
        print("scene:", scene)
        try:
            target = polisher.decide_target(
                scene,
                SELF_AWARENESS,
                CONCEPTS,
            )
        except Exception as exc:
            print("RAISED:", type(exc).__name__, exc)
            continue

        print("target repr:", repr(target))
        print("target len:", len(target))
        print("contains raw id:", ("user:" in target) or ("group:" in target))


if __name__ == "__main__":
    main()
