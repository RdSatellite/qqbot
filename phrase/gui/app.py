# app.py (phrase.gui) 创建 Phrase 管理界面的 Flask 应用

import json
import logging

from flask import Flask, jsonify, render_template, request
from pydantic import BaseModel, Field

from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm import StructuredLLM, StructuredReq
from sgllm.llm.structured.lib import send_structured
from sgllm.message import AssistantMessage, SystemMessage, UserMessage
from sgllm.store.provider.lancedb import LanceDBStore

from phrase.store import (
    PhraseData,
    PhraseRecord,
    delete_phrases,
    get_phrases,
    list_phrases,
    search_phrases,
    update_phrase,
    write_phrases,
)


log = logging.getLogger("phrase.gui")

_FIELDS = ("original", "pattern", "answer_to", "demand", "emotion")


class _ParseFields(BaseModel):
    """解析原句得到的四个字段"""

    pattern: str = Field(description="句式组成")
    answer_to: str = Field(description="对什么样的东西作出回应？")
    demand: str = Field(description="表达了什么样的观点？")
    emotion: str = Field(description="在什么样的情绪下作出的表达？")


_PARSE_PROMPT = """
你正在分析一个 Phrase（一个句子或习惯表达）。

请根据「原句」，填写以下字段：

- pattern: 句式组成
- answer_to: 对什么样的东西作出回应？
- demand: 表达了什么样的观点？
- emotion: 在什么样的情绪下作出的表达？

规则：

1. 每个字段用一句简短的话概括
2. 只根据原句推断，不要编造不存在的信息
3. 禁止使用 Markdown
4. 参考给定示例的颗粒度与风格
"""

_CASE_LIMIT = 2     # 作为 Context Learning 注入的已标注 Phrase 数量上限


def _to_json(data: PhraseData, score: float | None = None) -> dict:
    """把 PhraseData 转为前端使用的 dict"""

    payload = data.payload
    item = {
        "id": data.id,
        "original": payload.original,
        "pattern": payload.pattern,
        "answer_to": payload.answer_to,
        "demand": payload.demand,
        "emotion": payload.emotion,
    }
    if score is not None:
        item["score"] = score
    return item


def create_app(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    llm: StructuredLLM,
) -> Flask:
    """创建 Phrase 管理界面应用"""

    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/annotate")
    def annotate():
        return render_template("annotate.html")

    @app.get("/edit/<int:phrase_id>")
    def edit(phrase_id: int):
        try:
            data = get_phrases(store, [phrase_id])[0]
        except KeyError:
            return "Phrase not found", 404
        return render_template("edit.html", phrase=_to_json(data))

    @app.get("/api/phrases")
    def api_list_phrases():
        query = (request.args.get("q") or "").strip()

        if query:
            results = search_phrases(store, embed, query, limit=32)
            return jsonify({
                "phrases": [_to_json(data, score) for data, score in results],
            })

        results = list_phrases(store)
        return jsonify({
            "phrases": [_to_json(data) for data in results],
        })

    @app.post("/api/phrases/parse")
    def parse_phrase():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"err": "请求体必须是 JSON 对象"}), 400

        original = body.get("original")
        if not isinstance(original, str) or not original.strip():
            return jsonify({"err": "字段 original 不能为空"}), 400

        # 取已标注的 Phrase 作为 Context Learning 示例（按 id 取最新的两条）
        cases = list_phrases(store)[-_CASE_LIMIT:]
        messages = [SystemMessage(_PARSE_PROMPT)]
        for data in cases:
            p = data.payload
            messages.append(UserMessage(f"[原句]\n{p.original}"))
            messages.append(AssistantMessage(json.dumps({
                "pattern": p.pattern,
                "answer_to": p.answer_to,
                "demand": p.demand,
                "emotion": p.emotion,
            }, ensure_ascii=False)))
        messages.append(UserMessage(f"[原句]\n{original.strip()}"))

        req: StructuredReq[_ParseFields] = {
            "messages": messages,
            "schema": _ParseFields,
        }
        try:
            fields = send_structured(llm, req)
        except Exception:
            log.exception("failed to parse phrase")
            return jsonify({"err": "解析失败，请稍后重试"}), 502

        return jsonify({
            "pattern": fields.pattern,
            "answer_to": fields.answer_to,
            "demand": fields.demand,
            "emotion": fields.emotion,
        })

    @app.post("/api/phrases")
    def post_phrase():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"err": "请求体必须是 JSON 对象"}), 400

        values: dict[str, str] = {}
        for name in _FIELDS:
            raw = body.get(name)
            if not isinstance(raw, str) or not raw.strip():
                return jsonify({"err": f"字段 {name} 不能为空"}), 400
            values[name] = raw.strip()

        record = PhraseRecord(**values)
        ids = write_phrases(store, embed, [record])
        return jsonify({"ok": True, "id": ids[0]}), 201

    @app.put("/api/phrases/<int:phrase_id>")
    def put_phrase(phrase_id: int):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"err": "请求体必须是 JSON 对象"}), 400

        values: dict[str, str] = {}
        for name in _FIELDS:
            raw = body.get(name)
            if not isinstance(raw, str) or not raw.strip():
                return jsonify({"err": f"字段 {name} 不能为空"}), 400
            values[name] = raw.strip()

        new_id = update_phrase(store, embed, phrase_id, PhraseRecord(**values))
        return jsonify({"ok": True, "id": new_id})

    @app.delete("/api/phrases/<int:phrase_id>")
    def remove_phrase(phrase_id: int):
        delete_phrases(store, [phrase_id])
        return jsonify({"ok": True})

    return app
