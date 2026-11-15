# Orator interview practice

A four-question practice interview. The camera and microphone stream to the server for the whole interview, one short piece per second, over a websocket that stays open. The recording is saved at `backend/data/recordings/<session>.webm`. Every few seconds the server runs Whisper (`base` from Hugging Face, change it with `STT_MODEL`) on the new microphone audio and sends the text back. Sending an answer is still a normal request: the server stores that text and chooses the next question. The first transcription downloads the model into `backend/data/models`.

Use Chrome or Edge. Allow the camera and microphone when the room opens. Other browsers can type the answer while the stream continues.

## Run

From this folder, use two terminals.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173

## Docker

From this folder:

```bash
docker compose up --build
```

Open http://127.0.0.1:8080

The web container serves the page and forwards `/api`, including the camera stream, to the API container. Interviews and recordings stay in the `interview-data` volume. Set `OPENAI_API_KEY` in the shell before `docker compose up` when you want the model interviewer.

## Optional model

Export `OPENAI_API_KEY` before starting the backend, or put it in `.env` in this folder. `OPENAI_MODEL` defaults to `gpt-4o-mini`. The screens and URLs stay the same. With no key, the built-in interviewer runs on your machine.

## Where the flow lives

- `frontend/src/media.js` — camera, microphone, the live stream, and spoken questions
- `backend/app/recording.py` — writes the incoming audio and video
- `frontend/src/api.js` — the only requests the browser makes
- `backend/app/service.py` — load session, ask the interviewer, save, return
- `backend/app/engine.py` — next question and score
- `backend/app/db.py` — interviews, turns, and the report

The backend terminal prints each step: started, answer saved, report written. It does not print your answers.
