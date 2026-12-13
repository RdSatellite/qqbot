# test_levelt_chain.py 串联 decide_target -> predict -> reorganize -> encode
# 观察 style 与 _CHANGE_LIMIT 对 encode 输入/输出的影响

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
from sgllm.llm.structured import StructuredReq
from sgllm.message import SystemMessage, UserMessage

from app.agent.chatbot.prompt import SYSTEM_PROMPT
from app.agent.polisher.impls.levelt import (
    LeveltPolisher,
    StyleOutput,
    EncodeOutput,
    _BUDGET,
    _CHANGE_LIMIT,
    _STYLE_SYSTEM_PROMPT,
    _ENCODE_SYSTEM_PROMPT,
    _split_sentences,
)


def encode_debug(
    polisher: LeveltPolisher,
    target: str,
    expected_changes: list[str],
    scene: list[str],
    self_awareness: str,
    related_concepts: list[str],
):
    """镜像 LeveltPolisher.encode，同时返回 style / 被选中的 changes 供观察。"""

    all_changes_text = "\n".join(expected_changes) or "(None)"

    style_req: StructuredReq[StyleOutput] = {
        "messages": [
            SystemMessage(_STYLE_SYSTEM_PROMPT),
            UserMessage(
                f"[你打算达成的目标]\n{target or '(None)'}\n\n"
                f"[期待的变化（由主要到次要排序）]\n"
                f"{all_changes_text}\n\n"
                f"[当前正在发生]\n"
                f"{chr(10).join(scene) or '(None)'}\n\n"
                f"[你的自我认知]\n"
                f"{self_awareness or '(None)'}\n\n"
                f"[相关概念]\n"
                f"{chr(10).join(related_concepts) or '(None)'}"
            ),
        ],
        "schema": StyleOutput,
    }

    style = polisher._llm.send_structured(style_req).style
    budget = _BUDGET[style]

    change_limit = _CHANGE_LIMIT[style]
    if change_limit is None:
        selected = expected_changes
    else:
        selected = expected_changes[:change_limit]

    changes_text = "\n".join(selected) or "(None)"

    encode_req: StructuredReq[EncodeOutput] = {
        "messages": [
            SystemMessage(_ENCODE_SYSTEM_PROMPT),
            UserMessage(
                f"[目标]\n{target or '(None)'}\n\n"
                f"[期待的变化（由主要到次要排序）]\n"
                f"{changes_text}\n\n"
                f"[回复预算]\n最多 {budget} 条\n\n"
                f"[当前正在发生]\n"
                f"{chr(10).join(scene) or '(None)'}\n\n"
                f"[你的自我认知]\n"
                f"{self_awareness or '(None)'}\n\n"
                f"[相关概念]\n"
                f"{chr(10).join(related_concepts) or '(None)'}"
            ),
        ],
        "schema": EncodeOutput,
    }

    result = polisher._llm.send_structured(encode_req)
    messages = _split_sentences([
        item.strip()
        for item in result.messages
        if item.strip()
    ])

    return style, budget, selected, messages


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
        cache=None,
        system_prompt=SYSTEM_PROMPT,
    )

    for name, start, end in CASES:
        scene = scene_of(messages[start:end])
        print(f"\n=== {name} ===")

        target = polisher.decide_target(
            scene, SYSTEM_PROMPT, concepts
        )
        print("target:", repr(target))

        changes = polisher.predict(
            target, scene, SYSTEM_PROMPT, concepts
        )
        changes = polisher.reorganize(
            target, changes, scene, SYSTEM_PROMPT, concepts
        )

        print("changes（reorganize 后）:")
        for index, change in enumerate(changes, start=1):
            print(f"  {index}. {change}")

        style, budget, selected, messages_out = encode_debug(
            polisher, target, changes, scene, SYSTEM_PROMPT, concepts
        )

        print(f"style: {style} (message budget: {budget})")
        print(f"selected changes: {len(selected)} / {len(changes)}")
        for index, change in enumerate(selected, start=1):
            print(f"  {index}. {change}")

        print("messages:")
        for index, message in enumerate(messages_out, start=1):
            print(f"  {index}. {message}")


if __name__ == "__main__":
    main()
