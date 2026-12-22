import { GET, revalidate } from 'app/humans.txt/route'
import { fetchCsrfTokenServer } from 'server/fetchCsrfTokenServer'

jest.mock('next/server', () => ({
  NextResponse: class MockNextResponse {
    body: string
    status: number
    headers: Headers

    constructor(body: string, init?: { status?: number; headers?: Record<string, string> }) {
      this.body = body
      this.status = init?.status ?? 200
      this.headers = new Headers(init?.headers)
    }

    async text() {
      return this.body
    }
  },
}))

jest.mock('server/fetchCsrfTokenServer', () => ({
  fetchCsrfTokenServer: jest.fn(),
}))

const mockFetchCsrfTokenServer = fetchCsrfTokenServer as jest.Mock

const mockLeaders = {
  leader1: { id: '1', login: 'arkid15r', name: 'Arkadii Yakovets', avatarUrl: null },
  leader2: { id: '2', login: 'kasya', name: 'Kate Golovanova', avatarUrl: null },
  leader3: { id: '3', login: 'mamicidal', name: 'Starr Brown', avatarUrl: null },
}

describe('GET /humans.txt', () => {
  const originalGraphqlUrl = process.env.NEXT_SERVER_GRAPHQL_URL
  const originalFetch = global.fetch

  beforeEach(() => {
    process.env.NEXT_SERVER_GRAPHQL_URL = 'http://backend:8000/graphql/'
    mockFetchCsrfTokenServer.mockResolvedValue('csrf-token')
  })

  afterEach(() => {
    process.env.NEXT_SERVER_GRAPHQL_URL = originalGraphqlUrl
    global.fetch = originalFetch
    jest.clearAllMocks()
  })

  it('sets 24 hour revalidation', () => {
    expect(revalidate).toBe(86400)
  })

  it('lists project leaders before contributors with 24 hour cache headers', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        data: {
          ...mockLeaders,
          topContributors: [
            { id: '4', login: 'contrib-one', name: 'Contributor One', avatarUrl: null },
            { id: '5', login: 'contrib-two', name: null, avatarUrl: null },
          ],
        },
      }),
    }) as jest.Mock

    const response = await GET()
    const text = await response.text()

    expect(response.status).toBe(200)
    expect(response.headers.get('Content-Type')).toBe('text/plain; charset=utf-8')
    expect(response.headers.get('Cache-Control')).toBe(
      'public, max-age=86400, s-maxage=86400, stale-while-revalidate=86400'
    )
    expect(text.indexOf('/* TEAM */')).toBeLessThan(text.indexOf('/* CONTRIBUTORS */'))
    expect(text).toContain(
      'Name: Arkadii Yakovets\nRole: Project Leader\nGitHub: https://github.com/arkid15r'
    )
    expect(text).toContain('Name: Contributor One\nGitHub: https://github.com/contrib-one')
    expect(text).toContain('Name: contrib-two\nGitHub: https://github.com/contrib-two')
    expect(global.fetch).toHaveBeenCalledWith(
      'http://backend:8000/graphql/',
      expect.objectContaining({
        method: 'POST',
        next: { revalidate: 86400 },
      })
    )
  })

  it('deduplicates leaders from the contributors section', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        data: {
          ...mockLeaders,
          topContributors: [
            { id: '1', login: 'ARKID15R', name: 'Arkadii Yakovets', avatarUrl: null },
            { id: '4', login: 'contrib-one', name: 'Contributor One', avatarUrl: null },
          ],
        },
      }),
    }) as jest.Mock

    const response = await GET()
    const text = await response.text()

    expect(text.match(/github\.com\/arkid15r/gi)).toHaveLength(1)
    expect(text).toContain('github.com/contrib-one')
  })

  it('returns 503 without caching when NEXT_SERVER_GRAPHQL_URL is missing', async () => {
    delete process.env.NEXT_SERVER_GRAPHQL_URL

    const response = await GET()

    expect(response.status).toBe(503)
    expect(response.headers.get('Cache-Control')).toBe('no-store')
  })

  it('returns 503 without caching when GraphQL returns errors', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        errors: [{ message: 'Query failed' }],
      }),
    }) as jest.Mock

    const response = await GET()

    expect(response.status).toBe(503)
    expect(response.headers.get('Cache-Control')).toBe('no-store')
  })
})
