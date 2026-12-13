# test_levelt_target_real.py 用导出的真实数据观察 decide_target 的行为

import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=True)

from sgllm.llm.provider.deepseek import DeepSeek

from app.agent.chatbot.prompt import SYSTEM_PROMPT
from app.agent.polisher.impls.levelt import LeveltPolisher


def load_messages() -> list[dict]:
    rows = [
        json.loads(line)
        for line in (ROOT / "data/lancedb_export/history_messages.jsonl")
        .open(encoding="utf-8")
    ]
    rows.sort(key=lambda row: row["payload"]["at"])
    return [row["payload"] for row in rows]


def scene_of(messages: list[dict]) -> list[str]:
    lines = []
    for payload in messages:
        stamp = datetime.fromtimestamp(payload["at"]).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        if payload["role"] == "assistant":
            lines.append(f"assistant: {payload['content']}")
        else:
            user_name = payload.get("user_name") or "Unknown"
            lines.append(
                f"user: [{stamp}] {user_name}: {payload['content']}"
            )
    return lines


def load_concepts() -> list[str]:
    rows = [
        json.loads(line)
        for line in (ROOT / "data/lancedb_export/reko_claims.jsonl")
        .open(encoding="utf-8")
    ]
    claims = [
        row["payload"]
        for row in rows
        if row["payload"]["status"] == "active"
    ]

    lines = ["- nvk:"]
    for claim in claims:
        lines.append(f"  - [{claim['confidence']}] {claim['text']}")
    return ["\n".join(lines)]


CASES = [
    ("recent-axis", 295, 307),
    ("tool-schema", 265, 279),
    ("report-request", 270, 281),
]


def main() -> None:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY is missing")

    messages = load_messages()
    concepts = load_concepts()

    llm = DeepSeek(api_key=api_key)
    polisher = LeveltPolisher(
        llm=llm,
        cache=None,          # decide_target 不使用 cache
        system_prompt=SYSTEM_PROMPT,
    )

    for name, start, end in CASES:
        scene = scene_of(messages[start:end])
        print(f"\n=== {name} ({len(scene)} messages) ===")
        print("scene head:", scene[:3])
        print("scene tail:", scene[-2:])

        try:
            target = polisher.decide_target(
                scene,
                SYSTEM_PROMPT,
                concepts,
            )
        except Exception as exc:
            print("RAISED:", type(exc).__name__, exc)
            continue

        print("target repr:", repr(target))
        print("target len:", len(target))
        print("contains raw id:", ("user:" in target) or ("group:" in target))


if __name__ == "__main__":
    main()
