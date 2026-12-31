# agent.py (bot.agent.director) 定义 DirectorAgent 的资产加载与提示词

from pathlib import Path

from bot.utils import load_markdown


_ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets" / "agent"

_PERSONA_FILE = "persona.md"
_SCENE_FILE = "scene.md"

DEFAULT_PERSONA = "dafeiyu"

DIRECTOR_ROLE = """
你是一位导演，正在记录一场虚构的对话。以下「角色设定」和「场景设定」是这场创作的
背景，对话记录里的角色正在这个场景中与对方交流。你的任务不是回答对方的问题，
而是推演角色接下来最可能会说出的下一句话。
""".strip()

OUTPUT_RULES = """
输出要求：
- 只输出角色说出的这一句对话本身，纯口语文本。
- 不要任何旁白、动作描写、神态描写、心理描写或场景描写。
- 不要角色名前缀、引号、标题、列表、步骤或 Markdown 语法。
- 不要说「作为 AI」「好的」之类的话，直接输出那句话。
""".strip()


def _asset_path(persona: str, filename: str) -> Path:
    """定位某个角色的资产文件路径，拒绝非法角色名"""

    if not persona or "/" in persona or "\\" in persona or ".." in persona:
        raise ValueError(f"非法的角色名：{persona!r}")

    return _ASSETS_DIR / persona / filename


def load_persona(persona: str = DEFAULT_PERSONA) -> str:
    """加载角色设定（persona.md）"""

    return load_markdown(_asset_path(persona, _PERSONA_FILE))


def load_scene(persona: str = DEFAULT_PERSONA) -> str:
    """加载虚构场景（scene.md）"""

    return load_markdown(_asset_path(persona, _SCENE_FILE))


def build_director_prompt(persona: str, scene: str) -> str:
    """把角色设定、场景设定与指令组装成 Director 的 system prompt"""

    return "\n\n".join([
        DIRECTOR_ROLE,
        "## 角色设定\n" + persona,
        "## 场景设定\n" + scene,
        "## 对话记录说明\n"
        "对话记录中 role=user 的消息是对方（窗口那头的人）说的话，"
        "role=assistant 的消息是角色说过的话。"
        "最后一条 user 消息是你需要回应的内容。",
        OUTPUT_RULES,
    ])
