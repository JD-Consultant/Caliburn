"""以一次短交易保存開場、原輸入及本輪訊息，提交後才回結果。"""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from caliburn.modules.interview.application.errors import InterviewTurnNotFoundError
from caliburn.modules.interview.application.persistence import (
    InterviewRepository,
    InterviewUnitOfWork,
)
from caliburn.modules.interview.application.results import MessageView, message_view
from caliburn.modules.interview.domain.models.interview_turn import InterviewTurn
from caliburn.modules.interview.domain.models.message_content import (
    AnswerInput,
    Question,
)


def record_opening(
    *, workspace_id: UUID, text: str, uow_factory: Callable[[], InterviewUnitOfWork]
) -> MessageView:
    with uow_factory() as uow:
        result = prepare_opening(workspace_id=workspace_id, text=text, turns=uow.turns)
        uow.commit()
    return result


def prepare_opening(
    *, workspace_id: UUID, text: str, turns: InterviewRepository
) -> MessageView:
    """共用開場規則與同文查回；回傳尚待呼叫端提交，不管理交易。"""
    candidate = InterviewTurn.create_opening(workspace_id=workspace_id, text=text)
    turn = turns.get_or_create_for_update(candidate)
    return message_view(turn.turn_id, turn.record_opening(text))


def record_turn_input(
    *,
    workspace_id: UUID,
    turn_id: UUID,
    text: str,
    uow_factory: Callable[[], InterviewUnitOfWork],
) -> MessageView:
    candidate = InterviewTurn.create_conversation(
        workspace_id=workspace_id, turn_id=turn_id, text=text
    )
    with uow_factory() as uow:
        turn = uow.turns.get_or_create_for_update(candidate)
        result = message_view(turn.turn_id, turn.record_input(text))
        uow.commit()
    return result


def record_consultant_message(
    *,
    workspace_id: UUID,
    turn_id: UUID,
    text: str,
    uow_factory: Callable[[], InterviewUnitOfWork],
) -> MessageView:
    with _edit_turn(uow_factory, workspace_id=workspace_id, turn_id=turn_id) as turn:
        return message_view(turn_id, turn.record_text("consultant", text))


def record_questions(
    *,
    workspace_id: UUID,
    turn_id: UUID,
    questions: Sequence[Question],
    uow_factory: Callable[[], InterviewUnitOfWork],
) -> tuple[MessageView, ...]:
    with _edit_turn(uow_factory, workspace_id=workspace_id, turn_id=turn_id) as turn:
        messages = turn.record_questions(questions)
        return tuple(message_view(turn_id, message) for message in messages)


def record_pending_questions(
    *,
    workspace_id: UUID,
    turn_id: UUID,
    questions: Sequence[Question],
    uow_factory: Callable[[], InterviewUnitOfWork],
) -> tuple[MessageView, ...]:
    """在同一輪次鎖內查回或保存待答題批。"""
    with _edit_turn(uow_factory, workspace_id=workspace_id, turn_id=turn_id) as turn:
        messages = turn.record_pending_questions(questions)
        return tuple(message_view(turn_id, message) for message in messages)


def record_answers(
    *,
    workspace_id: UUID,
    turn_id: UUID,
    answers: Sequence[AnswerInput],
    uow_factory: Callable[[], InterviewUnitOfWork],
) -> tuple[MessageView, ...]:
    with _edit_turn(uow_factory, workspace_id=workspace_id, turn_id=turn_id) as turn:
        messages = turn.record_answers(answers)
        return tuple(message_view(turn_id, message) for message in messages)


@contextmanager
def _edit_turn(
    uow_factory: Callable[[], InterviewUnitOfWork], *, workspace_id: UUID, turn_id: UUID
) -> Iterator[InterviewTurn]:
    """鎖定既有輪次，領域操作成功後才保存並提交。"""
    with uow_factory() as uow:
        turn = uow.turns.get_for_update(workspace_id=workspace_id, turn_id=turn_id)
        if turn is None:
            raise InterviewTurnNotFoundError("指定訪談輪次不存在")
        yield turn
        uow.turns.save(turn)
        uow.commit()
