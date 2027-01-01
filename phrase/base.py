# base.py (phrase) 给出 phrase 的基础定义

from abc import ABC, abstractmethod


class Phrase(ABC):
    """Phrase 是一种句式，或是习惯的表达"""

    @property
    def original(self) -> str:
        """原句"""
        raise NotImplementedError

    @property
    def pattern(self) -> str:
        """句式组成"""
        raise NotImplementedError

    @property
    def answer_to(self) -> str:
        """对什么样的东西作出回应？"""
        raise NotImplementedError

    @property
    def demand(str) -> str:
        """表达了什么样的观点？"""
        raise NotImplementedError

    @property
    def emotion(str) -> str:
        """在什么样的情绪下作出的表达？"""
        raise NotImplementedError
