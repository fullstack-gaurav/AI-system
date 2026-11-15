async function request(path, options = {}) {
  let response
  try {
    response = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error('Cannot reach the server. Start the backend on port 8000, then try again.')
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(readError(data))
  }
  return data
}

function readError(data) {
  if (typeof data.error === 'string' && data.error) return data.error
  if (typeof data.detail === 'string' && data.detail) return data.detail
  if (Array.isArray(data.detail)) {
    const messages = data.detail
      .map((item) => (typeof item?.msg === 'string' ? item.msg : ''))
      .filter(Boolean)
    if (messages.length) return messages.join(' ')
  }
  return 'The server could not complete that step.'
}

export function getHealth() {
  return request('/api/health')
}

export function createInterview(body) {
  return request('/api/interviews', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getInterview(id) {
  return request(`/api/interviews/${id}`)
}

export function submitAnswer(id, answer) {
  return request(`/api/interviews/${id}/answers`, {
    method: 'POST',
    body: JSON.stringify({ answer }),
  })
}
