import { useEffect, useRef, useState } from 'react'
import { createInterview, getHealth, getInterview, submitAnswer } from './api.js'
import { cameraMessage, openCamera, speak, stopStream, streamToServer } from './media.js'

const STORAGE_KEY = 'orator-interview-id'

const EXAMPLES = [
  { role: 'Backend engineer', focus: 'designing APIs' },
  { role: 'Product manager', focus: 'prioritizing a roadmap' },
  { role: 'Data analyst', focus: 'explaining a metric' },
]

export default function App() {
  const [session, setSession] = useState(null)
  const [health, setHealth] = useState(null)
  const [booting, setBooting] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const sending = useRef(false)

  useEffect(() => {
    let cancelled = false
    getHealth()
      .then((data) => {
        if (!cancelled) setHealth(data)
      })
      .catch(() => {
        if (!cancelled) setHealth({ ok: false })
      })
    const savedId = sessionStorage.getItem(STORAGE_KEY)
    if (!savedId) {
      setBooting(false)
      return () => {
        cancelled = true
      }
    }
    getInterview(savedId)
      .then((data) => {
        if (!cancelled) setSession(data)
      })
      .catch(() => {
        sessionStorage.removeItem(STORAGE_KEY)
      })
      .finally(() => {
        if (!cancelled) setBooting(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (session?.interview?.id) {
      sessionStorage.setItem(STORAGE_KEY, session.interview.id)
    }
  }, [session])

  function remember(next) {
    setSession(next)
    setError('')
  }

  async function start(draft) {
    if (sending.current) return
    sending.current = true
    setBusy(true)
    setError('')
    try {
      remember(await createInterview(draft))
    } catch (err) {
      setError(err.message)
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  async function answer(text) {
    if (sending.current || !session) return
    sending.current = true
    setBusy(true)
    setError('')
    try {
      remember(await submitAnswer(session.interview.id, text))
    } catch (err) {
      setError(err.message)
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  function reset() {
    sessionStorage.removeItem(STORAGE_KEY)
    setSession(null)
    setError('')
  }

  const view = !session ? 'setup' : session.interview.status === 'completed' ? 'report' : 'interview'

  return (
    <div className="shell">
        <div className={view === 'interview' ? 'sheet sheet-wide' : 'sheet'}>
        <header className="top">
          <div className="brand">Orator</div>
          <div className="brand-note">Practice interview</div>
        </header>
        {booting ? (
          <section className="panel">
            <p className="status">Loading your interview…</p>
          </section>
        ) : view === 'setup' ? (
          <Setup health={health} busy={busy} error={error} onStart={start} />
        ) : view === 'interview' ? (
          <Room session={session} busy={busy} error={error} onAnswer={answer} />
        ) : (
          <Report session={session} onReset={reset} />
        )}
      </div>
    </div>
  )
}

function Setup({ health, busy, error, onStart }) {
  const [name, setName] = useState('')
  const [role, setRole] = useState('')
  const [focus, setFocus] = useState('')
  const ready = name.trim() && role.trim() && focus.trim() && !busy

  function submit(event) {
    event.preventDefault()
    if (!ready) return
    onStart({ candidate_name: name, role, focus })
  }

  return (
    <section className="panel">
      <p className="kicker">Four questions</p>
      <h1>Practice an interview.</h1>
      <p className="lede">
        Your camera and microphone stream to the server for the whole interview. Sending an answer is a separate request, and the server chooses the next question.
      </p>
      <HealthLine health={health} />
      <p className="hint">The server turns the microphone into text. You can also type while the camera stays on.</p>
      <form onSubmit={submit} className="stack">
        <label>
          Your name
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            autoComplete="name"
            autoFocus
            maxLength={80}
          />
        </label>
        <label>
          Role
          <input
            value={role}
            onChange={(event) => setRole(event.target.value)}
            placeholder="Backend engineer"
            maxLength={80}
          />
        </label>
        <label>
          What should the interview focus on?
          <input
            value={focus}
            onChange={(event) => setFocus(event.target.value)}
            placeholder="designing APIs"
            maxLength={120}
          />
        </label>
        <div className="chips" aria-label="Example roles">
          {EXAMPLES.map((example) => (
            <button
              key={example.role}
              type="button"
              className="chip"
              onClick={() => {
                setRole(example.role)
                setFocus(example.focus)
              }}
            >
              {example.role}
            </button>
          ))}
        </div>
        {error ? <p className="error" role="alert">{error}</p> : null}
        <div className="actions">
          <button className="primary" type="submit" disabled={!ready}>
            {busy ? 'Opening the interview…' : 'Begin interview'}
          </button>
        </div>
      </form>
    </section>
  )
}

function Room({ session, busy, error, onAnswer }) {
  const { interview, transcript, current_question: question } = session
  const videoRef = useRef(null)
  const heard = useRef('')
  const typingRef = useRef(false)
  const [cameraAttempt, setCameraAttempt] = useState(0)
  const [cameraError, setCameraError] = useState('')
  const [phase, setPhase] = useState('speaking')
  const [heardText, setHeardText] = useState('')
  const [typed, setTyped] = useState('')
  const [typing, setTyping] = useState(false)
  const [edited, setEdited] = useState(false)
  const [streamStatus, setStreamStatus] = useState({ state: 'connecting', receivedBytes: 0, transcript: '' })
  const last = interview.question_number === interview.question_total
  const baseline = useRef({ question, text: '' })
  if (baseline.current.question !== question) {
    baseline.current = { question, text: streamStatus.transcript || '' }
  }
  const serverAnswer = wordsSince(streamStatus.transcript, baseline.current.text)
  const answerText = (edited ? typed : serverAnswer || heardText).trim()
  const ready = Boolean(answerText) && !busy && phase !== 'speaking'

  useEffect(() => () => window.speechSynthesis?.cancel(), [])

  useEffect(() => {
    const handle = { current: null }
    let stream
    let cancelled = false
    setCameraError('')
    setStreamStatus({ state: 'connecting', receivedBytes: 0, transcript: '' })
    openCamera()
      .then((next) => {
        if (cancelled) {
          stopStream(next)
          return
        }
        stream = next
        if (videoRef.current) videoRef.current.srcObject = next
        handle.current = streamToServer(interview.id, next, (status) => {
          if (cancelled) return
          setStreamStatus((current) => ({
            state: status.state,
            receivedBytes: status.receivedBytes ?? current.receivedBytes,
            transcript: typeof status.transcript === 'string' ? status.transcript : current.transcript,
          }))
        })
        if (cancelled) handle.current.stop()
      })
      .catch((err) => {
        if (!cancelled) setCameraError(cameraMessage(err))
      })
    return () => {
      cancelled = true
      handle.current?.stop()
      stopStream(stream)
    }
  }, [cameraAttempt, interview.id])

  useEffect(() => {
    heard.current = ''
    setHeardText('')
    setTyped('')
    setEdited(false)
    const controller = new AbortController()
    let cancelled = false
    setPhase('speaking')
    speak(question, controller.signal).then((status) => {
      if (cancelled) return
      if (status === 'blocked') {
        setPhase('ready')
        return
      }
      setPhase(typingRef.current ? 'typing' : 'listening')
    })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [question])

  function submit(event) {
    event.preventDefault()
    if (!ready) return
    onAnswer(answerText)
  }

  async function playQuestion() {
    setPhase('speaking')
    const status = await speak(question)
    if (status === 'aborted') return
    setPhase(typingRef.current ? 'typing' : 'listening')
  }

  function useTyping() {
    typingRef.current = true
    setTyping(true)
    window.speechSynthesis?.cancel()
    setPhase('typing')
  }

  const phaseLabel = {
    speaking: 'Orator is speaking',
    listening: 'Listening',
    typing: 'Typing',
    ready: 'Ready',
  }[phase]

  return (
    <section className="room">
      <div className="stage">
        <video
          ref={videoRef}
          autoPlay
          muted
          playsInline
          hidden={Boolean(cameraError)}
          aria-label="Your camera"
        />
        {cameraError ? (
          <div className="stage-fallback">
            <p>{cameraError}</p>
            <button
              className="chip"
              type="button"
              onClick={() => {
                setCameraError('')
                setCameraAttempt((attempt) => attempt + 1)
              }}
            >
              Turn camera on
            </button>
          </div>
        ) : null}
        <div className={`presence ${phase}`}>
          <span className="pulse" />
          {phaseLabel}
        </div>
        {serverAnswer || (phase === 'listening' && heardText) ? (
          <p className="caption" aria-live="polite">{serverAnswer || heardText}</p>
        ) : null}
      </div>
      <div className="panel room-side">
        <div className="progress">
          <p>Question {interview.question_number} of {interview.question_total}</p>
          <div className="dots" aria-hidden="true">
            {Array.from({ length: interview.question_total }, (_, index) => {
              const state = index + 1 < interview.question_number ? 'done' : index + 1 === interview.question_number ? 'now' : ''
              return <span key={index} className={state} />
            })}
          </div>
        </div>
        <p className="meta">{interview.role} · {interview.focus}</p>
        <h1 className="question" aria-live="polite">{question}</h1>
        <form onSubmit={submit} className="stack">
          {phase === 'listening' || phase === 'typing' ? (
            <label>
              Your answer
              <textarea
                value={edited ? typed : serverAnswer || heardText}
                onChange={(event) => {
                  setEdited(true)
                  setTyped(event.target.value)
                }}
                rows={5}
                maxLength={4000}
                placeholder="A few sentences is enough. Say what you did, why, and what changed."
                disabled={busy}
              />
            </label>
          ) : null}
          <p className={streamStatus.state === 'error' ? 'error' : 'hint'} role="status">
            {streamLabel(streamStatus)}
          </p>
          {error ? <p className="error" role="alert">{error}</p> : null}
          {busy ? (
            <p className="status">
              {last ? 'Saving your answer and writing the report…' : 'Saving your answer and choosing the next question…'}
            </p>
          ) : phase === 'speaking' ? (
            <p className="hint">
              {typing
                ? 'The interviewer is asking this question.'
                : 'The microphone turns on when the question ends.'}
            </p>
          ) : phase === 'ready' ? (
            <p className="hint">Play the question, then answer out loud.</p>
          ) : (
            <p className="hint">
              {serverAnswer
                ? 'Send answer posts the server transcript. That request chooses the next question.'
                : 'The server is turning the microphone into text. The first words can take a few seconds.'}
            </p>
          )}
          <div className="actions">
            {phase === 'ready' ? (
              <button className="primary" type="button" onClick={playQuestion}>
                Play question
              </button>
            ) : (
              <button className="primary" type="submit" disabled={!ready}>
                {last ? 'Finish interview' : 'Send answer'}
              </button>
            )}
            {phase === 'listening' ? (
              <button className="chip" type="button" onClick={useTyping} disabled={busy}>
                Type instead
              </button>
            ) : null}
          </div>
        </form>
      </div>
      {transcript.length > 0 ? (
        <div className="saved saved-span">
          <h2>Saved on the server</h2>
          {transcript.map((turn) => (
            <article key={turn.position}>
              <p className="meta">Question {turn.position}</p>
              <p className="saved-q">{turn.question}</p>
              <p>{turn.answer}</p>
            </article>
          ))}
        </div>
      ) : null}
    </section>
  )
}

function wordsSince(full, earlier) {
  const text = (full || '').trim()
  const start = (earlier || '').trim()
  if (!text) return ''
  if (!start) return text
  if (text.startsWith(start)) return text.slice(start.length).trim()
  return text
}

function streamLabel(status) {
  if (status.state === 'connecting') return 'Opening the camera stream to the server…'
  if (status.state === 'streaming') return `Streaming camera and microphone · ${formatBytes(status.receivedBytes)} received`
  if (status.state === 'error') return 'The stream to the server stopped. You can still answer.'
  return 'Stream saved on the server.'
}

function formatBytes(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function Report({ session, onReset }) {
  const { interview, transcript, report } = session
  return (
    <section className="panel">
      <p className="kicker">{interview.candidate_name} · {interview.role}</p>
      <div className="score-row">
        <p className="score">{report.overall_score}</p>
        <div>
          <h1>Interview report</h1>
          <p className="lede">{report.summary}</p>
        </div>
      </div>
      <div className="split">
        <div>
          <h2>What worked</h2>
          <ul>
            {report.strengths.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
        <div>
          <h2>What to tighten</h2>
          <ul>
            {report.improvements.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>
      <div className="saved">
        <h2>Each question</h2>
        {transcript.map((turn) => (
          <article key={turn.position}>
            <div className="turn-head">
              <p className="meta">Question {turn.position}</p>
              <p className="turn-score">{turn.score}</p>
            </div>
            <p className="saved-q">{turn.question}</p>
            <p>{turn.answer}</p>
            {turn.note ? <p className="note">{turn.note}</p> : null}
          </article>
        ))}
      </div>
      <div className="actions">
        <button className="primary" type="button" onClick={onReset}>
          Practice again
        </button>
      </div>
      <p className="session-id">
        Session {interview.id}
        {interview.engine === 'openai' ? ' · scored by the model' : ' · scored on this machine'}
      </p>
    </section>
  )
}

function HealthLine({ health }) {
  if (!health) return <p className="hint">Checking the server…</p>
  if (!health.ok) {
    return (
      <p className="error" role="alert">
        The backend is not reachable on port 8000.
      </p>
    )
  }
  if (health.engine === 'openai') {
    return <p className="hint">A model will write the questions and the score.</p>
  }
  return <p className="hint">Running on this machine. No model key is set.</p>
}
