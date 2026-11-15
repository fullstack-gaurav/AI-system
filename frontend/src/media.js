export function canListen() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)
}

export function cameraMessage(error) {
  if (error?.name === 'NotAllowedError') {
    return 'Allow the camera to appear in the interview. You can still speak or type your answer.'
  }
  if (error?.name === 'NotFoundError') {
    return 'No camera was found. You can still speak or type your answer.'
  }
  return 'The camera could not start. You can still speak or type your answer.'
}

export async function openCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    const error = new Error('This browser cannot open a camera.')
    error.name = 'NotSupportedError'
    throw error
  }
  return navigator.mediaDevices.getUserMedia({
    video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
}

export function streamToServer(interviewId, mediaStream, onStatus) {
  let recorder = null
  let socket = null
  let stopped = false
  let pending = Promise.resolve()
  let attempts = 0

  function connect() {
    if (stopped) return
    socket = new WebSocket(streamUrl(interviewId))
    socket.binaryType = 'arraybuffer'
    onStatus?.({ state: 'connecting' })

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        onStatus?.({
          state: 'streaming',
          receivedBytes: data.received_bytes || 0,
          transcript: typeof data.transcript === 'string' ? data.transcript : '',
        })
      } catch {
        onStatus?.({ state: 'streaming' })
      }
    }
    socket.onclose = () => {
      if (stopped) return
      attempts += 1
      if (attempts > 5) {
        onStatus?.({ state: 'error' })
        return
      }
      window.setTimeout(connect, 400)
    }
    socket.onopen = () => {
      if (stopped || typeof MediaRecorder === 'undefined') {
        socket.close()
        onStatus?.({ state: 'error' })
        return
      }
      attempts = 0
      if (recorder && recorder.state !== 'inactive') recorder.stop()
      const mimeType = ['video/webm;codecs=vp8,opus', 'video/webm'].find((type) => MediaRecorder.isTypeSupported(type))
      recorder = mimeType ? new MediaRecorder(mediaStream, { mimeType }) : new MediaRecorder(mediaStream)
      const active = socket
      recorder.ondataavailable = (event) => {
        pending = pending.then(async () => {
          if (!event.data?.size || active.readyState !== WebSocket.OPEN) return
          active.send(await event.data.arrayBuffer())
        })
      }
      recorder.start(1000)
      onStatus?.({ state: 'streaming' })
    }
  }

  connect()

  return {
    stop() {
      stopped = true
      const finishing = recorder
      const finishingSocket = socket
      if (finishing && finishing.state !== 'inactive') {
        finishing.onstop = () => {
          pending.finally(() => {
            if (finishingSocket && (finishingSocket.readyState === WebSocket.OPEN || finishingSocket.readyState === WebSocket.CONNECTING)) {
              finishingSocket.close()
            }
          })
        }
        finishing.stop()
        return
      }
      if (finishingSocket && (finishingSocket.readyState === WebSocket.OPEN || finishingSocket.readyState === WebSocket.CONNECTING)) {
        finishingSocket.close()
      }
    },
  }
}

export function stopStream(stream) {
  stream?.getTracks().forEach((track) => track.stop())
}

export function speak(text, signal) {
  return new Promise((resolve) => {
    const synth = window.speechSynthesis
    if (!synth || signal?.aborted) {
      resolve(signal?.aborted ? 'aborted' : 'unavailable')
      return
    }
    synth.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = 'en-US'
    utterance.rate = 0.96
    const voice = pickVoice(synth.getVoices())
    if (voice) utterance.voice = voice

    let settled = false
    const finish = (status) => {
      if (settled) return
      settled = true
      window.clearTimeout(blockedTimer)
      if (status === 'blocked') synth.cancel()
      resolve(status)
    }
    const blockedTimer = window.setTimeout(() => {
      if (!synth.speaking) finish('blocked')
    }, 800)
    utterance.onstart = () => window.clearTimeout(blockedTimer)
    utterance.onend = () => finish('done')
    utterance.onerror = () => finish('error')
    if (signal) {
      signal.addEventListener(
        'abort',
        () => {
          synth.cancel()
          finish('aborted')
        },
        { once: true },
      )
    }
    window.setTimeout(() => {
      if (settled || signal?.aborted) {
        finish('aborted')
        return
      }
      synth.resume()
      synth.speak(utterance)
    }, 60)
  })
}

export function listen({ onTranscript, onError }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!Recognition) return { stop() {} }
  const recognition = new Recognition()
  recognition.continuous = true
  recognition.interimResults = true
  recognition.lang = 'en-US'
  let finals = ''
  let active = true

  recognition.onresult = (event) => {
    let interim = ''
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      const piece = event.results[index][0]?.transcript || ''
      if (event.results[index].isFinal) finals = `${finals} ${piece}`.replace(/\s+/g, ' ').trim()
      else interim += piece
    }
    onTranscript?.(`${finals} ${interim}`.replace(/\s+/g, ' ').trim())
  }

  recognition.onerror = (event) => {
    if (event.error === 'aborted' || event.error === 'no-speech') return
    active = false
    onError?.(new Error(listenMessage(event.error)))
  }

  recognition.onend = () => {
    if (!active) return
    window.setTimeout(() => {
      if (!active) return
      try {
        recognition.start()
      } catch {
        // A restart can overlap the previous start. The next onend tries again.
      }
    }, 250)
  }

  try {
    recognition.start()
  } catch (error) {
    onError?.(error instanceof Error ? error : new Error('The microphone could not start.'))
  }

  return {
    stop() {
      active = false
      try {
        recognition.stop()
      } catch {
        // Already stopped.
      }
    },
  }
}

function streamUrl(interviewId) {
  const devServer = window.location.port === '5173'
  const origin = devServer ? 'http://127.0.0.1:8000' : window.location.origin
  const url = new URL(`/api/interviews/${interviewId}/stream`, origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.toString()
}

function pickVoice(voices) {
  return (
    voices.find((voice) => voice.lang?.toLowerCase().startsWith('en') && /samantha|google|natural|aria/i.test(voice.name))
    || voices.find((voice) => voice.lang?.toLowerCase().startsWith('en'))
    || null
  )
}

function listenMessage(code) {
  if (code === 'not-allowed' || code === 'service-not-allowed') {
    return 'Allow the microphone so the interviewer can hear you, or type your answer.'
  }
  if (code === 'audio-capture') return 'No microphone was found. Type your answer instead.'
  if (code === 'network') {
    return 'Voice transcription could not reach the speech service. Type your answer, or try the microphone again.'
  }
  return 'Voice transcription is unavailable right now. Type your answer, or try the microphone again.'
}
