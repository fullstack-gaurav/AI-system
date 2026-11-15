"""Who picks the next question and the score.

Both interviewers return the same shape, so the rest of the app does not care
which one ran:

  {"kind": "question", "question": "..."}
  {"kind": "report", "turns": [...], "report": {...}}

`local` runs on this machine and needs no API key.
`openai` sends the transcript to a model. The session keeps the choice made
when the interview started.
"""

import json
import os
import re
import urllib.error
import urllib.request

from app.errors import EngineError

QUESTION_TOTAL = 4


def mode() -> str:
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return "openai"
    return "local"


def opening(engine_name: str, candidate_name: str, role: str, focus: str) -> str:
    if engine_name == "local":
        return _local_opening(candidate_name, role, focus)
    data = _call_model(
        _instructions(),
        _prompt(candidate_name, role, focus, QUESTION_TOTAL, [], "question"),
    )
    return _question_from(data)


def continue_interview(
    *,
    engine_name: str,
    candidate_name: str,
    role: str,
    focus: str,
    question_total: int,
    answered_turns: list[dict],
) -> dict:
    if engine_name == "local":
        return _local_continue(candidate_name, role, focus, question_total, answered_turns)
    expect = "report" if len(answered_turns) >= question_total else "question"
    data = _call_model(
        _instructions(),
        _prompt(candidate_name, role, focus, question_total, answered_turns, expect),
    )
    if expect == "question":
        return {"kind": "question", "question": _question_from(data)}
    graded, report = _report_from(data, question_total)
    return {"kind": "report", "turns": graded, "report": report}


def _local_opening(candidate_name: str, role: str, focus: str) -> str:
    return (
        f"{candidate_name}, thanks for making time. This is a {role} interview, "
        f"centered on {focus}. Start with a recent piece of work where {focus} "
        f"was your responsibility. What did you own, and what changed because of it?"
    )


def _local_continue(
    candidate_name: str,
    role: str,
    focus: str,
    question_total: int,
    answered_turns: list[dict],
) -> dict:
    if len(answered_turns) >= question_total:
        graded = []
        for turn in answered_turns:
            score, note = _score_answer(turn["answer"])
            graded.append(
                {
                    "position": turn["position"],
                    "score": score,
                    "note": note,
                }
            )
        return {"kind": "report", "turns": graded, "report": _local_report(graded)}

    last_answer = answered_turns[-1]["answer"]
    asked = len(answered_turns)
    snippet = _snippet(last_answer) or "that work"
    if asked == 1:
        question = (
            f'You mentioned "{snippet}". Walk me through one decision in that work. '
            f"What were the options, and why did you choose the one you did?"
        )
    elif asked == 2:
        question = (
            f"Suppose you join as a {role} and work on {focus} is slipping. "
            f"How would you figure out what is actually wrong in the first week?"
        )
    elif asked == question_total - 1:
        question = (
            f"Last one, {candidate_name}. Tell me about a time you changed someone's mind "
            f"in a discussion about {focus}. What did you say, and what happened next?"
        )
    else:
        raise EngineError("This practice interview has no question for that step.")
    return {"kind": "question", "question": question}


def _score_answer(answer: str) -> tuple[int, str]:
    """A stand-in for a model grade. It looks for length, a reason, and a result."""
    text = " ".join(answer.split())
    words = text.split()
    sentences = [part for part in re.split(r"[.!?]+", text) if part.strip()]
    lowered = text.lower()
    score = 15
    missing = []

    if len(words) >= 80:
        score += 25
    elif len(words) >= 35:
        score += 18
    elif len(words) >= 15:
        score += 8
    else:
        missing.append("Say more about what you personally did.")

    if len(sentences) >= 3:
        score += 15
    elif len(sentences) >= 2:
        score += 8
    else:
        missing.append("Break the answer into the situation, the action, and the result.")

    if any(
        token in lowered
        for token in (
            "because",
            "so that",
            "the reason",
            "i chose",
            "we chose",
            "tradeoff",
            "trade-off",
            "instead of",
        )
    ):
        score += 20
    else:
        missing.append("Add the reason you chose that approach.")

    if re.search(r"\d", text) or _has_phrase(
        lowered,
        ("for example", "for instance", "reduced", "increased", "shipped", "launched", "built", "led"),
    ):
        score += 20
    else:
        missing.append("Add a concrete example or a result.")

    if not missing:
        score += 5
    score = max(0, min(100, score))
    if not missing:
        note = f'Grounded in "{_snippet(text)}", with a reason and an outcome.'
    else:
        note = " ".join(missing)
    return score, note


def _local_report(graded: list[dict]) -> dict:
    overall = round(sum(turn["score"] for turn in graded) / len(graded))
    strengths = [turn["note"] for turn in graded if turn["score"] >= 75]
    improvements = [turn["note"] for turn in graded if turn["score"] < 75]
    if not strengths:
        strengths = ["You completed all four questions."]
    if not improvements:
        improvements = [
            "These answers were specific. Next time, say what you would measure after the decision."
        ]
    if overall >= 80:
        summary = "A strong practice round. Your answers were specific and explained the reasoning."
    elif overall >= 60:
        summary = "A solid start. The stronger answers named what you did and why. The others need a clearer result."
    else:
        summary = "The interview is complete. Next time, use three beats: what you did, why you chose it, and what changed."
    return {
        "overall_score": overall,
        "summary": summary,
        "strengths": _unique(strengths)[:3],
        "improvements": _unique(improvements)[:3],
    }


def _instructions() -> str:
    return (
        "You are a hiring interviewer running a live interview. "
        "Ask exactly one question at a time. Never answer it yourself and never coach during the interview. "
        f"The interview is {QUESTION_TOTAL} questions long. "
        "Use details the candidate actually said. "
        "Return JSON only. "
        'While questions remain, return {"kind":"question","question":"..."}. '
        "After the final answer, return "
        '{"kind":"report","report":{"overall_score":0,"summary":"...","strengths":["..."],'
        '"improvements":["..."],"turns":[{"position":1,"score":0,"note":"..."}]}}. '
        "Scores are integers from 0 to 100. Notes are one sentence tied to that answer. "
        "Score every question position."
    )


def _prompt(
    candidate_name: str,
    role: str,
    focus: str,
    question_total: int,
    answered_turns: list[dict],
    expect: str,
) -> str:
    lines = [
        f"Candidate: {candidate_name}",
        f"Role: {role}",
        f"Focus: {focus}",
        f"Interview length: {question_total} questions.",
        "",
        "Transcript:",
    ]
    if not answered_turns:
        lines.append("(none yet)")
    for turn in answered_turns:
        lines.append(f"Q{turn['position']}: {turn['question']}")
        lines.append(f"A{turn['position']}: {turn['answer']}")
    lines.append("")
    if expect == "question":
        lines.append(f"Ask question {len(answered_turns) + 1} now. Return kind=question.")
    else:
        lines.append("The interview is over. Score every answer and return kind=report.")
    return "\n".join(lines)


def _call_model(system: str, user: str) -> dict:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise EngineError("No model key is set.")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    payload = {
        "model": model,
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            body = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:240]
        raise EngineError(f"The model request failed ({exc.code}). {detail}") from exc
    except urllib.error.URLError as exc:
        raise EngineError(f"Could not reach the model. {exc.reason}") from exc
    try:
        content = body["choices"][0]["message"]["content"]
        return json.loads(content)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise EngineError("The model returned something this app could not read.") from exc


def _question_from(data: dict) -> str:
    if not isinstance(data, dict):
        raise EngineError("The model did not return a question.")
    question = data.get("question")
    if data.get("kind") != "question" or not isinstance(question, str) or not question.strip():
        raise EngineError("The model did not return a question.")
    return question.strip()


def _report_from(data: dict, question_total: int) -> tuple[list[dict], dict]:
    if not isinstance(data, dict) or data.get("kind") != "report":
        raise EngineError("The model did not return a report.")
    report = data.get("report")
    if not isinstance(report, dict):
        raise EngineError("The model report was empty.")
    turns = report.get("turns")
    if not isinstance(turns, list):
        raise EngineError("The model report did not score the questions.")
    by_position = {}
    for item in turns:
        if not isinstance(item, dict) or "position" not in item:
            continue
        try:
            by_position[int(item["position"])] = item
        except (TypeError, ValueError):
            continue
    graded = []
    for position in range(1, question_total + 1):
        item = by_position.get(position)
        if item is None:
            raise EngineError("The model report skipped a question.")
        note = item.get("note")
        if not isinstance(note, str) or not note.strip():
            raise EngineError("The model report left out a note.")
        graded.append(
            {
                "position": position,
                "score": _clamp_score(item.get("score")),
                "note": note.strip(),
            }
        )
    summary = report.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise EngineError("The model report had no summary.")
    return graded, {
        "overall_score": _clamp_score(report.get("overall_score")),
        "summary": summary.strip(),
        "strengths": _phrases(report.get("strengths")),
        "improvements": _phrases(report.get("improvements")),
    }


def _clamp_score(value: object) -> int:
    try:
        score = int(value)
    except (TypeError, ValueError) as exc:
        raise EngineError("The model returned a score this app could not read.") from exc
    return max(0, min(100, score))


def _phrases(value: object) -> list[str]:
    if not isinstance(value, list):
        return ["See the notes on each question."]
    phrases = [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return phrases[:3] or ["See the notes on each question."]


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(phrase)}\b", text) for phrase in phrases)


def _snippet(answer: str) -> str:
    words = answer.replace('"', "").replace("\n", " ").split()
    clip = " ".join(words[:12])
    if len(words) > 12:
        clip += "…"
    return clip


def _unique(items: list[str]) -> list[str]:
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen
