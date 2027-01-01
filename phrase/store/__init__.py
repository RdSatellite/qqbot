# package store (phrase.store) 提供 Phrase 的向量存储

from .data import PhraseData, PhraseRecord
from .lib import (
    delete_phrases,
    get_phrases,
    list_phrases,
    search_phrases,
    update_phrase,
    write_phrases,
)
from .schema import EMBED_DIM, PHRASES_SCHEMA, TABLE_NAME, ensure_phrases_table


__all__ = [
    "PhraseRecord",
    "PhraseData",
    "write_phrases",
    "update_phrase",
    "search_phrases",
    "get_phrases",
    "list_phrases",
    "delete_phrases",
    "EMBED_DIM",
    "PHRASES_SCHEMA",
    "TABLE_NAME",
    "ensure_phrases_table",
]
