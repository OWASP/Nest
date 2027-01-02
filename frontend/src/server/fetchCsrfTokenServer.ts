export const fetchCsrfTokenServer = async (): Promise<string> => {
  if (!process.env.NEXT_SERVER_CSRF_URL) {
    throw new Error('NEXT_SERVER_CSRF_URL is not configured')
  }
  const response = await fetch(process.env.NEXT_SERVER_CSRF_URL, {
    cache: 'no-store',
    credentials: 'include',
    method: 'GET',
    // `no-store` skips the fetch cache, but Next.js still memoizes identical GETs within a render.
    // A signal (never aborted) opts out of that, so each call fetches a fresh token.
    signal: new AbortController().signal,
  })

  if (!response.ok) {
    throw new Error(`Failed to fetch CSRF token: ${response.status} ${response.statusText}`)
  }
  const data = await response.json()

  return data.csrftoken
}
