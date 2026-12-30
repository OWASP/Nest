import { getCsrfToken, getFilteredIcons, handleSocialUrls } from 'utils/utility'

jest.mock('server/fetchCsrfToken', () => ({
  fetchCsrfToken: jest.fn(() => Promise.resolve('abc123')),
}))

describe('utility tests', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    Object.defineProperty(document, 'cookie', {
      writable: true,
      value: '',
    })
  })

  test('returns CSRF token when it exists in cookies', async () => {
    document.cookie = 'csrftoken=abc123; otherkey=xyz789'
    const result = await getCsrfToken()
    expect(result).toBe('abc123')
  })

  test('returns new token when no cookies are present', async () => {
    document.cookie = ''
    const result = await getCsrfToken()
    expect(result).toBe('abc123')
  })

  test('returns new csrftoken when csrftoken cookie is not present', async () => {
    document.cookie = 'someid=xyz789; othercookie=123'
    const result = await getCsrfToken()
    expect(result).toBe('abc123')
  })

  test('returns first csrftoken value when multiple cookies exist', async () => {
    document.cookie = 'csrftoken=first; csrftoken=second; otherid=xyz789'
    const result = await getCsrfToken()
    expect(result).toBe('first')
  })

  test('handles cookie with no value', async () => {
    document.cookie = 'csrftoken=; otherid=xyz789'
    const result = await getCsrfToken()
    expect(result).toBe('abc123')
  })

  test('handles malformed cookie string', async () => {
    document.cookie = 'csrftoken; otherid=xyz789'
    const result = await getCsrfToken()
    expect(result).toBe('abc123')
  })
})

describe('handleSocialUrls', () => {
  const titleOf = (url: string) => handleSocialUrls([url])[0].title

  test('maps known social hostnames to their titles', () => {
    expect(titleOf('https://www.youtube.com/@OWASPGLOBAL')).toBe('YouTube')
    expect(titleOf('https://x.com/owasp')).toBe('X (formerly Twitter)')
    expect(titleOf('https://www.linkedin.com/company/owasp')).toBe('LinkedIn')
    expect(titleOf('https://owasp.slack.com/archives/project-nest')).toBe('Slack')
  })

  test('maps legacy twitter.com links to X', () => {
    expect(titleOf('https://twitter.com/owasp')).toBe('X (formerly Twitter)')
    expect(titleOf('https://www.twitter.com/owasp')).toBe('X (formerly Twitter)')
  })

  test('does not match domains that merely end with a known key', () => {
    expect(titleOf('https://www.dropbox.com/s/slides.pdf')).toBe('Social Links')
    expect(titleOf('https://www.linux.com/news')).toBe('Social Links')
  })

  test('does not match a known key that appears only in the path or query', () => {
    expect(titleOf('https://example.org/redirect?to=https://x.com/owasp')).toBe('Social Links')
    expect(titleOf('https://owasp.org/www-chapter-x.com/')).toBe('Social Links')
  })

  // Intentional: matching is by exact domain or subdomain, so country-code
  // variants of a known domain are not treated as that network. Do not switch
  // back to substring matching to make these match.
  test('does not match country-code variants of a known domain', () => {
    expect(titleOf('https://www.google.com.au/maps')).toBe('Social Links')
    expect(titleOf('https://www.youtube.com.br/watch?v=abc')).toBe('Social Links')
  })

  test('falls back to Social Links for invalid URLs', () => {
    expect(titleOf('not a url')).toBe('Social Links')
  })

  test('preserves the original URL and order', () => {
    const urls = ['https://twitter.com/owasp', 'https://www.meetup.com/owasp-london/']
    expect(handleSocialUrls(urls).map((item) => item.url)).toEqual(urls)
  })
})

describe('getFilteredIcons', () => {
  test('omits updatedAt when the entity has no updated date', () => {
    expect(
      getFilteredIcons({ name: 'Test Project', updatedAt: null } as never, [
        'starsCount',
        'updatedAt',
      ])
    ).toEqual({})
  })

  test('omits createdAt when the date string is invalid', () => {
    expect(
      getFilteredIcons({ name: 'Test Project', createdAt: 'not-a-date' } as never, ['createdAt'])
    ).toEqual({})
  })

  test('still formats valid dates as relative times', () => {
    const result = getFilteredIcons(
      { name: 'Test Project', createdAt: '2020-01-01T00:00:00Z' } as never,
      ['createdAt']
    )
    expect(result.createdAt).toMatch(/ago$/)
  })
})
