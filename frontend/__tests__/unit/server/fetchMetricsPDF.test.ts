import { handleAppError } from 'app/global-error'
import { fetchMetricsPDF } from 'server/fetchMetricsPDF'

jest.mock('app/global-error', () => ({
  handleAppError: jest.fn(),
}))

describe('fetchMetricsPDF', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
    jest.clearAllMocks()
  })

  it('reports a network failure when the PDF request rejects', async () => {
    const error = new TypeError('Failed to fetch')
    globalThis.fetch = jest.fn().mockRejectedValueOnce(error)

    await expect(fetchMetricsPDF('overview/pdf', 'metrics')).resolves.toBeUndefined()

    expect(handleAppError).toHaveBeenCalledWith(error)
  })

  it('reports an HTTP error when the PDF request returns a 500 response', async () => {
    globalThis.fetch = jest.fn().mockResolvedValueOnce({
      ok: false,
      status: 500,
      statusText: 'Internal Server Error',
    })

    await expect(fetchMetricsPDF('overview/pdf', 'metrics')).resolves.toBeUndefined()

    expect(handleAppError).toHaveBeenCalledTimes(1)
    expect(handleAppError).toHaveBeenCalledWith(
      new Error('Failed to fetch PDF: 500 Internal Server Error')
    )
  })
})
