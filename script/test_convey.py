# test_convey.py 直接测 ConveyTool.__call__ 的核心抽取逻辑。
#
# 不构造 FunctionTool、不实例化框架的 Outbox：
# 用一个带属性的假 self + 假 outbox 直接调用未绑定方法。

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# convey.py 只为类型注解 import Outbox；这里 stub 掉整个发送层
fake_send = types.ModuleType("app.qq.send")


class Outbox:  # 仅用于让 import 通过，不会实例化
    pass


fake_send.Outbox = Outbox
sys.modules["app.qq.send"] = fake_send

from app.agent.chatbot.tools.convey import ConveyTool


class FakeOutbox:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def put_message(self, **kwargs) -> None:
        self.sent.append(dict(kwargs))


def call(messages):
    fake_self = types.SimpleNamespace(
        outbox=FakeOutbox(),
        chat_scope="c2c",
        chat_id="chat-1",
        reply_to="msg-1",
    )
    result = ConveyTool.__call__(fake_self, {"messages": messages})
    return result, fake_self.outbox.sent


def main() -> None:
    cases = [
        ["a", " b ", "", "c"],
        [],
        ["  ", ""],
        "not-a-list",
        [1, 2, 3],
    ]

    for messages in cases:
        try:
            result, sent = call(messages)
        except Exception as exc:
            print(repr(messages), "-> RAISED", type(exc).__name__, exc)
        else:
            print(repr(messages), "->", repr(result))
            print("   extracted:", sent)


if __name__ == "__main__":
    main()
