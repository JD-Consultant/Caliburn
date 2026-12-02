"""訪談工具完整結果；不截斷正文或擴大選取。"""

import json
from collections.abc import Mapping
from typing import Literal
from uuid import UUID

from langchain_core.tools import ToolException

from caliburn.modules.interview.application.results import TranscriptMessage


def rejection(code: str, message: str, next_action: str) -> ToolException:
    return ToolException(
        json.dumps(
            {
                "status": "rejected",
                "code": code,
                "message": message,
                "next_action": next_action,
            },
            ensure_ascii=False,
        )
    )


def _encode_interview(items: list[dict[str, str | None]]) -> str:
    return json.dumps({"data_kind": "interview", "messages": items}, ensure_ascii=False)


def _split_index(items: list[dict[str, str | None]], size: int, limit: int) -> int:
    # 每則都加上預設 JSON 陣列分隔符，從固定包裝扣回第一則多算的一份。
    separator_size = len(", ")
    initial_size = len(_encode_interview([])) - separator_size
    chunk_size = initial_size
    chunk_starts = [0]
    suffix_size = size
    first_fitting_suffix = 0
    for index, item in enumerate(items):
        weight = len(json.dumps(item, ensure_ascii=False)) + separator_size
        if index and chunk_size + weight > limit:
            chunk_starts.append(index)
            chunk_size = initial_size
        chunk_size += weight
        if suffix_size > limit:
            first_fitting_suffix = index + 1
        suffix_size -= weight
    if len(chunk_starts) == 2:
        # 所有可行切點介於最早放得下的後段與最長的前段；盡量留在原中點。
        return min(chunk_starts[1], max(len(items) // 2, first_fitting_suffix))
    # 各片依序取最長可讀前綴，單則超量自成一片。按片數平分，下一輪仍可沿用此分片。
    return chunk_starts[len(chunk_starts) // 2]


def bounded_interview(
    messages: tuple[TranscriptMessage, ...],
    *,
    refs: Mapping[UUID, str],
    selection: Literal["messages", "range"],
    limit: int,
) -> str:
    items = [
        {
            "ref": refs[message.message_id],
            "speaker": message.speaker,
            "kind": message.kind,
            "text": message.text,
            "reply_to": refs[message.reply_to_message_id]
            if message.reply_to_message_id is not None
            else None,
        }
        for message in messages
    ]
    encoded = _encode_interview(items)
    if len(encoded) <= limit:
        return encoded
    if len(messages) == 1:
        next_action = (
            "單則完整原話已超出容量，請由應用調整讀取容量；不要重試相同參數或要求截斷。"
        )
    else:
        split = _split_index(items, len(encoded), limit)
        queries: list[dict[str, object]] = []
        for part in (messages[:split], messages[split:]):
            if selection == "range":
                query: dict[str, object] = {
                    "kind": "range",
                    "start_ref": refs[part[0].message_id],
                    "end_ref": refs[part[-1].message_id],
                }
            else:
                query = {
                    "kind": "messages",
                    "refs": [refs[message.message_id] for message in part],
                }
            queries.append({"query": query})
        next_action = "請分別呼叫 read_interview：" + json.dumps(
            queries, ensure_ascii=False
        )
    raise rejection(
        "read_limit_exceeded",
        "指定訪談的完整結果超過讀取容量，未回傳部分正文。",
        next_action,
    )
