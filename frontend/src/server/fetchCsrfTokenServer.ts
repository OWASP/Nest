export const fetchCsrfTokenServer = async (): Promise<string> => {
  if (!process.env.NEXT_SERVER_CSRF_URL) {
    throw new Error('NEXT_SERVER_CSRF_URL is not configured')
  }
  const response = await fetch(process.env.NEXT_SERVER_CSRF_URL, {
    // A CSRF token must never be served from the Next.js fetch cache.
    cache: 'no-store',
    credentials: 'include',
    method: 'GET',
    // Next.js dedupes GET fetches within a render regardless of `cache`; a signal opts out.
    signal: new AbortController().signal,
  })

  if (!response.ok) {
    throw new Error(`Failed to fetch CSRF token: ${response.status} ${response.statusText}`)
  }
  const data = await response.json()

  return data.csrftoken
}
