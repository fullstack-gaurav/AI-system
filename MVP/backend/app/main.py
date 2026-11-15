import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db import Store
from app.engine import mode
from app.errors import EngineError, InterviewError
from app.recording import receive_recording
from app.service import fetch_interview, start_interview, submit_answer


def _load_env_file() -> None:
    candidates = [
        Path(__file__).resolve().parents[2] / ".env",
        Path(__file__).resolve().parents[1] / ".env",
    ]
    for path in candidates:
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os_key = key.strip()
            if not os_key or os_key in os.environ:
                continue
            os.environ[os_key] = value.strip().strip('"').strip("'")


def _configure_logging() -> None:
    logger = logging.getLogger("orator")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.propagate = False


_load_env_file()
store = Store()


@asynccontextmanager
async def _lifespan(_: FastAPI):
    _configure_logging()
    logging.getLogger("orator").info("ready · interviewer=%s", mode())
    yield


app = FastAPI(title="Orator interview", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateBody(BaseModel):
    candidate_name: str = ""
    role: str = ""
    focus: str = ""


class AnswerBody(BaseModel):
    answer: str = ""


@app.exception_handler(InterviewError)
def _interview_error(_, exc: InterviewError):
    return JSONResponse(status_code=exc.status, content={"error": exc.message})


@app.exception_handler(EngineError)
def _engine_error(_, exc: EngineError):
    return JSONResponse(status_code=502, content={"error": str(exc)})


@app.get("/api/health")
def health():
    return {"ok": True, "engine": mode()}


@app.post("/api/interviews")
def create_interview(body: CreateBody):
    return start_interview(store, body.candidate_name, body.role, body.focus)


@app.get("/api/interviews/{interview_id}")
def get_interview(interview_id: str):
    return fetch_interview(store, interview_id)


@app.post("/api/interviews/{interview_id}/answers")
def answer_interview(interview_id: str, body: AnswerBody):
    return submit_answer(store, interview_id, body.answer)


@app.websocket("/api/interviews/{interview_id}/stream")
async def interview_stream(websocket: WebSocket, interview_id: str):
    if store.get_interview(interview_id) is None:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    logging.getLogger("orator").info("%s stream opened", interview_id)
    try:
        await receive_recording(websocket, interview_id)
    except WebSocketDisconnect:
        logging.getLogger("orator").info("%s stream closed", interview_id)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
