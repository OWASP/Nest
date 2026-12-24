import { fetchCsrfTokenServer } from 'server/fetchCsrfTokenServer'

describe('fetchCsrfTokenServer', () => {
  const originalFetch = globalThis.fetch
  const originalCsrfUrl = process.env.NEXT_SERVER_CSRF_URL
  const mockFetch = jest.fn()

  beforeEach(() => {
    mockFetch.mockReset()
    globalThis.fetch = mockFetch as unknown as typeof fetch
    process.env.NEXT_SERVER_CSRF_URL = 'https://backend.test/csrf/'
  })

  afterAll(() => {
    globalThis.fetch = originalFetch
    process.env.NEXT_SERVER_CSRF_URL = originalCsrfUrl
  })

  it('fetches the token without using the Next.js fetch cache', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ csrftoken: 'fresh-token' }),
    })

    await expect(fetchCsrfTokenServer()).resolves.toBe('fresh-token')
    expect(mockFetch).toHaveBeenCalledWith(
      'https://backend.test/csrf/',
      expect.objectContaining({ cache: 'no-store' })
    )
  })

  it('returns a new token on every call', async () => {
    mockFetch
      .mockResolvedValueOnce({ ok: true, json: async () => ({ csrftoken: 'token-1' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ csrftoken: 'token-2' }) })

    await expect(fetchCsrfTokenServer()).resolves.toBe('token-1')
    await expect(fetchCsrfTokenServer()).resolves.toBe('token-2')
    expect(mockFetch).toHaveBeenCalledTimes(2)
  })

  it('passes a new abort signal on every call to opt out of Next.js request deduplication', async () => {
    mockFetch.mockResolvedValue({ ok: true, json: async () => ({ csrftoken: 'token' }) })

    await fetchCsrfTokenServer()
    await fetchCsrfTokenServer()

    const [firstSignal, secondSignal] = mockFetch.mock.calls.map(([, options]) => options.signal)
    expect(firstSignal).toBeInstanceOf(AbortSignal)
    expect(secondSignal).toBeInstanceOf(AbortSignal)
    expect(firstSignal).not.toBe(secondSignal)
  })

  it('throws when the CSRF URL is not configured', async () => {
    delete process.env.NEXT_SERVER_CSRF_URL

    await expect(fetchCsrfTokenServer()).rejects.toThrow('NEXT_SERVER_CSRF_URL is not configured')
    expect(mockFetch).not.toHaveBeenCalled()
  })

  it('throws when the backend responds with an error', async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 503, statusText: 'Service Unavailable' })

    await expect(fetchCsrfTokenServer()).rejects.toThrow(
      'Failed to fetch CSRF token: 503 Service Unavailable'
    )
  })
})
