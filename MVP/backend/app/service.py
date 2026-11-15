"""One interview is a loop.

1. The browser sends facts: who the person is, then each answer.
2. This module loads the session from the store.
3. The engine reads that session and returns the next question or a report.
4. The store saves that result in one write.
5. The browser renders the session that comes back.

The browser never chooses the next question. If the engine fails, nothing is saved,
so the candidate can submit the same answer again.
"""

import logging

from app.db import Store
from app.engine import QUESTION_TOTAL, continue_interview, mode, opening
from app.errors import InterviewError

log = logging.getLogger("orator")


def start_interview(store: Store, candidate_name: str, role: str, focus: str) -> dict:
    name = _text(candidate_name, "Name", 80)
    role = _text(role, "Role", 80)
    focus = _text(focus, "Focus", 120)
    engine_name = mode()
    question = opening(engine_name, name, role, focus)
    interview_id = store.create_interview(
        name=name,
        role=role,
        focus=focus,
        engine=engine_name,
        question_total=QUESTION_TOTAL,
        first_question=question,
    )
    log.info("started %s · %s · %s · %s", interview_id, engine_name, role, focus)
    return _required(store, interview_id)


def submit_answer(store: Store, interview_id: str, answer: str) -> dict:
    answer = _text(answer, "Answer", 4000)
    with store.lock_for(interview_id):
        session = store.get_interview(interview_id)
        if session is None:
            raise InterviewError(404, "This interview does not exist.")
        if session["interview"]["status"] == "completed":
            return session
        if not session["current_question"]:
            raise InterviewError(409, "This interview has no open question.")
        interview = session["interview"]
        position = interview["question_number"]
        answered_turns = [
            *session["transcript"],
            {
                "position": position,
                "question": session["current_question"],
                "answer": answer,
            },
        ]
        result = continue_interview(
            engine_name=interview["engine"],
            candidate_name=interview["candidate_name"],
            role=interview["role"],
            focus=interview["focus"],
            question_total=interview["question_total"],
            answered_turns=answered_turns,
        )
        store.apply_result(interview_id, position, answer, result)
        if result["kind"] == "question":
            log.info("%s saved answer %s · asking question %s", interview_id, position, position + 1)
        else:
            log.info(
                "%s saved answer %s · report %s",
                interview_id,
                position,
                result["report"]["overall_score"],
            )
        return _required(store, interview_id)


def fetch_interview(store: Store, interview_id: str) -> dict:
    return _required(store, interview_id)


def _required(store: Store, interview_id: str) -> dict:
    session = store.get_interview(interview_id)
    if session is None:
        raise InterviewError(404, "This interview does not exist.")
    return session


def _text(value: object, label: str, limit: int) -> str:
    if not isinstance(value, str):
        raise InterviewError(400, f"{label} is required.")
    text = value.strip()
    if not text:
        raise InterviewError(400, f"{label} is required.")
    if len(text) > limit:
        raise InterviewError(400, f"{label} must be under {limit} characters.")
    return text
