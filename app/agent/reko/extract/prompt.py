# prompt.py (app.agent.reko.extract.prompt) 定义抽取子代理的系统提示与任务描述

from sgllm.message import BaseMessage, ToolCallMessage, ToolMessage

from app.agent.reko.extract.event import RekoExtractEvent, MEMORY_LIMIT
from core.message import QQUserMessage


_REKO_TASK = (
    "根据下面的会话记录，判断是否有值得长期记住的论断。",
    "在需要时调用工具检索会话历史与已经存在的 claims，确认后提交。"
)


EXTRACT_SYSTEM_PROMPT = str(
    "你是 Reko，负责维护长期的概念记忆（claims）。"
    "你会收到一个会话记录，任务是从中识别值得长期记住的论断，"
    "并在确认后写入记忆。\n"
    "\n"
    "工作流程：\n"
    "1. 从回合记录中找出关于已出现 concept 的原子论断\n"
    "2. 对每个候选，先用 search_claims / list_claims 查重\n"
    "3. 证据不足或存在疑问时，用 search_history 回溯\n"
    "4. 通过 commit_claim 提交最终结论\n"
    "5. 没有值得记录的内容时直接结束，不做任何写入\n"
    "\n"
    "规则：\n"
    "- claim 必须原子、自包含，不依赖上下文指代\n"
    "- concept 应尽量使用对话中出现过的值（提示中已列出）\n"
    "- confidence 取值：spec（无证据的猜想）、maybe（仅间接证据）、"
    "prob（直接证据）、very likely（大量证据）、"
    "certain（大量证据且被对象本人明确陈述）\n"
    "- evidence 必须引用支持该论断的「事实」（见后文解释）\n"
    "- 已有相似 claim 时合并或更新；相反论断用 commit_claim 的 supersedes "
    "指定读取工具返回的别名（如 C2）\n"
    "- 不要输出面向用户的内容，最终回复只作为审计报告"
    "\n"
    "关于「事实」："
    "「事实」在系统中，消息本身被称为「事实」，即你所收到的消息内容"
    "「事实」本身已经被记录，因此你的工作重点并非记录已经发生过的事情，而是"
    "围绕会话中出现的 concepts，推断他们的身份、职责、偏好等个人画像，" 
    "刻画出对于 concepts 的认识"
    "\n"
    "关于「Assistant」："
    "会话消息中出现的「assistant」是你真正服务的对象，你应当使用 `assistant:me` 来指代他；"
    "相似地，你可以使用 `assistant:reko` 来指代自己，若需要建立关于你自己的 claims 。"
)


def _format_call(call: dict) -> str:
    function = call.get("function") or {}
    name = function.get("name", "?")
    arguments = function.get("arguments", "")
    return f"{name}({arguments})"


def _format_message(message: BaseMessage) -> str:
    match message:
        case ToolCallMessage():
            calls = " | ".join(_format_call(call) for call in message.tool_calls)
            return f"you[tool_calls] {calls}"

        case ToolMessage():
            return f"tool[{message.tool_call_id}] {message.content or ''}"

        case QQUserMessage():
            return f"{message.role}: {message.format()}"

        case _:
            return f"{message.role}: {message.content or ''}"


def build_prompt(event: RekoExtractEvent) -> str:
    """构造一次抽取任务的用户提示"""

    concepts = ", ".join(event.concepts)
    memory = "\n".join(
        _format_message(message) for message in event.memory[-MEMORY_LIMIT:]
    )

    return "\n".join([
        *_REKO_TASK,
        "",
        f"[会话] {event.chat_scope}:{event.chat_id}",
        f"[出现过的的 concept] {concepts}",
        "",
        "[本回合记忆]",
        memory,
    ])
