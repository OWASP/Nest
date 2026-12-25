import { handleAppError } from 'app/global-error'
import { fetchMetricsPDF } from 'server/fetchMetricsPDF'

jest.mock('app/global-error', () => ({
  handleAppError: jest.fn(),
}))

describe('fetchMetricsPDF', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('reports a network failure when the PDF request rejects', async () => {
    const error = new TypeError('Failed to fetch')
    globalThis.fetch = jest.fn().mockRejectedValueOnce(error)

    await expect(fetchMetricsPDF('overview/pdf', 'metrics')).resolves.toBeUndefined()

    expect(handleAppError).toHaveBeenCalledWith(error)
  })
})
