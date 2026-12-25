import { sendGAEvent } from '@next/third-parties/google'
import { screen, render, waitFor, fireEvent, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { debounce } from 'lodash'
import { useRouter } from 'next/navigation'
import React from 'react'

import { fetchAlgoliaData } from 'server/fetchAlgoliaData'
import { EMPTY_STATE_EXAMPLES } from 'utils/searchConstants'
import GlobalSearch from 'components/GlobalSearch'

jest.mock('next/navigation', () => ({
  useRouter: jest.fn(),
}))

jest.mock('@next/third-parties/google', () => ({
  sendGAEvent: jest.fn(),
}))

jest.mock('server/fetchAlgoliaData', () => ({
  fetchAlgoliaData: jest.fn(),
}))

jest.mock('lodash', () => ({
  ...jest.requireActual('lodash'),
  debounce: jest.fn((fn: (...args: unknown[]) => unknown) => {
    const debouncedFn = (...args: unknown[]) => fn(...args)
    debouncedFn.cancel = jest.fn()
    debouncedFn.flush = jest.fn()
    return debouncedFn
  }),
}))

jest.mock('react-icons/fa', () => ({
  FaSearch: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="fa-search-icon" {...props} />
  ),
  FaTimes: (props: React.SVGProps<SVGSVGElement>) => <svg data-testid="fa-times-icon" {...props} />,
}))

jest.mock('react-icons/fa6', () => ({
  FaUser: (props: React.SVGProps<SVGSVGElement>) => <svg data-testid="fa-user-icon" {...props} />,
  FaCalendar: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="fa-calendar-icon" {...props} />
  ),
  FaFolder: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="fa-folder-icon" {...props} />
  ),
  FaBuilding: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="fa-building-icon" {...props} />
  ),
  FaLocationDot: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="fa-location-icon" {...props} />
  ),
}))

jest.mock('react-icons/si', () => ({
  SiAlgolia: (props: React.SVGProps<SVGSVGElement>) => (
    <svg data-testid="si-algolia-icon" {...props} />
  ),
}))

const mockRouter = { push: jest.fn() }
const mockWindowOpen = jest.fn()
const realDebounce = jest.requireActual<typeof import('lodash')>('lodash').debounce
const immediateDebounce = ((fn: (...args: unknown[]) => unknown) => {
  return Object.assign((...args: unknown[]) => fn(...args), {
    cancel: jest.fn(),
    flush: jest.fn(),
  })
}) as unknown as typeof debounce

describe('GlobalSearch', () => {
  beforeEach(() => {
    localStorage.clear()
    ;(useRouter as jest.Mock).mockReturnValue(mockRouter)
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })
    jest.clearAllMocks()
    jest.mocked(debounce).mockImplementation(immediateDebounce)
    Object.defineProperty(globalThis, 'open', { value: mockWindowOpen, writable: true })
  })

  test('renders search trigger button', () => {
    render(<GlobalSearch />)
    expect(screen.getByLabelText('Open search')).toBeInTheDocument()
  })

  test('opens search overlay when trigger button is clicked', async () => {
    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
      expect(screen.getByPlaceholderText('Search the OWASP community...')).toBeInTheDocument()
    })
  })

  test('opens search overlay with / keyboard shortcut', async () => {
    render(<GlobalSearch />)
    fireEvent.keyDown(document.body, { key: '/' })

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })
  })

  test('closes search overlay with Escape key', async () => {
    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    fireEvent.keyDown(document, { key: 'Escape' })

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  test('closes search overlay when clicking on backdrop', async () => {
    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByLabelText('Close search'))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  test('shows placeholder text when no search query', async () => {
    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText(/Try searches like "OWASP", "London"/)).toBeInTheDocument()
    })
  })

  test('shows search results when typing', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
  })

  test('shows no results message for empty search results', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [],
      totalPages: 0,
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'nonexistent')

    await waitFor(() => {
      expect(screen.getByText(/No results found/)).toBeInTheDocument()
    })
  })

  test('clears search when clear button is clicked', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByLabelText('Clear search'))

    await waitFor(() => {
      expect(input).toHaveValue('')
    })
  })

  test('navigates to project page when clicking a project suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test Project'))

    expect(mockRouter.push).toHaveBeenCalledWith('/projects/test-project')
  })

  test('navigates to chapter page when clicking a chapter suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'chapters') {
        return Promise.resolve({
          hits: [{ key: 'test-chapter', name: 'Test Chapter' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Chapter')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test Chapter'))

    expect(mockRouter.push).toHaveBeenCalledWith('/chapters/test-chapter')
  })

  test('navigates to member page when clicking a user suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'users') {
        return Promise.resolve({
          hits: [{ key: 'test-user', name: 'Test User' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test User')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test User'))

    expect(mockRouter.push).toHaveBeenCalledWith('/members/test-user')
  })

  test('resets state when overlay is closed', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    fireEvent.keyDown(document, { key: 'Escape' })

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    // Reopen - should be clean
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      const newInput = screen.getByPlaceholderText('Search the OWASP community...')
      expect(newInput).toHaveValue('')
      expect(screen.getByText(/Try searches like "OWASP", "London"/)).toBeInTheDocument()
    })
  })

  test('shows Algolia attribution link in results', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Search by Algolia')).toBeInTheDocument()
    })
  })

  test('shows error message when search fails', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockRejectedValue(new Error('Search service error'))

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(
        screen.getByText('Search service is temporarily unavailable. Please try again later.')
      ).toBeInTheDocument()
    })
  })

  test('opens event URL when clicking an event suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'events') {
        return Promise.resolve({
          hits: [{ key: 'test-event', name: 'Test Event', url: 'https://example.com/event' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Event')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test Event'))

    expect(mockWindowOpen).toHaveBeenCalledWith(
      'https://example.com/event',
      '_blank',
      'noopener,noreferrer'
    )
  })

  test('ignores stale search responses', async () => {
    let resolveFirst: (value: { hits: { key: string; name: string }[]; totalPages: number }) => void
    const firstPromise = new Promise<{ hits: { key: string; name: string }[]; totalPages: number }>(
      (resolve) => {
        resolveFirst = resolve
      }
    )

    let callCount = 0
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      callCount++
      // First batch of calls (first keystroke) returns a slow, pending promise
      if (callCount <= 5) {
        return firstPromise
      }
      // Second batch (second keystroke) resolves immediately
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'second-result', name: 'Second Result' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')

    // Type first query (triggers slow request)
    await userEvent.type(input, 'a')

    // Type second query (triggers fast request that resolves first)
    await userEvent.type(input, 'b')

    await waitFor(() => {
      expect(screen.getByText('Second Result')).toBeInTheDocument()
    })

    // Now resolve the stale first request
    resolveFirst!({ hits: [{ key: 'stale-result', name: 'Stale Result' }], totalPages: 1 })

    // Wait a tick and verify stale result did NOT overwrite
    await waitFor(() => {
      expect(screen.getByText('Second Result')).toBeInTheDocument()
      expect(screen.queryByText('Stale Result')).not.toBeInTheDocument()
    })
  })

  test('ignores a pending response when the query changes during the debounce interval', async () => {
    jest.useFakeTimers()
    jest.mocked(debounce).mockImplementation(realDebounce as typeof debounce)
    let resolveFirst: (value: { hits: { key: string; name: string }[]; totalPages: number }) => void
    let resolveSecond: (value: {
      hits: { key: string; name: string }[]
      totalPages: number
    }) => void
    const firstPromise = new Promise<{ hits: { key: string; name: string }[]; totalPages: number }>(
      (resolve) => {
        resolveFirst = resolve
      }
    )
    const secondPromise = new Promise<{
      hits: { key: string; name: string }[]
      totalPages: number
    }>((resolve) => {
      resolveSecond = resolve
    })
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string, query: string) => {
      if (index !== 'projects') return Promise.resolve({ hits: [], totalPages: 0 })
      return query === 'first' ? firstPromise : secondPromise
    })

    try {
      render(<GlobalSearch />)
      fireEvent.click(screen.getByLabelText('Open search'))
      const input = screen.getByPlaceholderText('Search the OWASP community...')

      fireEvent.change(input, { target: { value: 'first' } })
      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(fetchAlgoliaData).toHaveBeenCalled()

      fireEvent.change(input, { target: { value: 'second' } })
      await act(async () => {
        resolveFirst!({ hits: [{ key: 'stale-result', name: 'Stale Result' }], totalPages: 1 })
        await firstPromise
      })

      expect(screen.queryByText('Stale Result')).not.toBeInTheDocument()
      expect(fetchAlgoliaData).toHaveBeenCalledTimes(5)

      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(fetchAlgoliaData).toHaveBeenCalledTimes(10)

      await act(async () => {
        resolveSecond!({ hits: [{ key: 'current-result', name: 'Current Result' }], totalPages: 1 })
        await secondPromise
      })
      expect(screen.getByText('Current Result')).toBeInTheDocument()
      expect(screen.queryByText('Stale Result')).not.toBeInTheDocument()
    } finally {
      jest.useRealTimers()
    }
  })

  test.each(['clear', 'close'])('cancels a queued search when the modal is %s', async (action) => {
    jest.useFakeTimers()
    jest.mocked(debounce).mockImplementation(realDebounce as typeof debounce)

    try {
      render(<GlobalSearch />)
      fireEvent.click(screen.getByLabelText('Open search'))
      const input = screen.getByPlaceholderText('Search the OWASP community...')
      fireEvent.change(input, { target: { value: 'queued query' } })

      if (action === 'clear') {
        fireEvent.click(screen.getByLabelText('Clear search'))
      } else {
        fireEvent.keyDown(document, { key: 'Escape' })
      }

      await act(async () => {
        jest.advanceTimersByTime(300)
      })

      expect(fetchAlgoliaData).not.toHaveBeenCalled()
    } finally {
      jest.useRealTimers()
    }
  })

  test('clears suggestions and error immediately when backspacing to empty', async () => {
    jest.useFakeTimers()
    jest.mocked(debounce).mockImplementation(realDebounce as typeof debounce)
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'loaded-project', name: 'Loaded Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    try {
      render(<GlobalSearch />)
      fireEvent.click(screen.getByLabelText('Open search'))
      const input = screen.getByPlaceholderText('Search the OWASP community...')

      fireEvent.change(input, { target: { value: 'loaded' } })
      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(screen.getByText('Loaded Project')).toBeInTheDocument()

      fireEvent.change(input, { target: { value: '' } })
      expect(screen.queryByText('Loaded Project')).not.toBeInTheDocument()
      expect(screen.getByText(EMPTY_STATE_EXAMPLES)).toBeInTheDocument()
      ;(fetchAlgoliaData as jest.Mock).mockRejectedValue(new Error('Search service error'))
      fireEvent.change(input, { target: { value: 'broken' } })
      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(
        screen.getByText('Search service is temporarily unavailable. Please try again later.')
      ).toBeInTheDocument()

      fireEvent.change(input, { target: { value: '   ' } })
      expect(
        screen.queryByText('Search service is temporarily unavailable. Please try again later.')
      ).not.toBeInTheDocument()
      expect(screen.getByText(EMPTY_STATE_EXAMPLES)).toBeInTheDocument()
    } finally {
      jest.useRealTimers()
    }
  })

  test('clears previous suggestions on query change so ArrowDown + Enter cannot open stale results or throw', async () => {
    jest.useFakeTimers()
    jest.mocked(debounce).mockImplementation(realDebounce as typeof debounce)
    let resolveSecond!: (value: {
      hits: { key: string; name: string }[]
      totalPages: number
    }) => void
    const secondPromise = new Promise<{
      hits: { key: string; name: string }[]
      totalPages: number
    }>((resolve) => {
      resolveSecond = resolve
    })
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string, query: string) => {
      if (index !== 'projects') return Promise.resolve({ hits: [], totalPages: 0 })
      if (query === 'first') {
        return Promise.resolve({
          hits: [{ key: 'first-project', name: 'First Project' }],
          totalPages: 1,
        })
      }
      return secondPromise
    })

    try {
      render(<GlobalSearch />)
      fireEvent.click(screen.getByLabelText('Open search'))
      const input = screen.getByPlaceholderText('Search the OWASP community...')

      fireEvent.change(input, { target: { value: 'first' } })
      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(screen.getByText('First Project')).toBeInTheDocument()

      fireEvent.change(input, { target: { value: 'second' } })
      expect(screen.getByText('Searching...')).toBeInTheDocument()
      expect(screen.queryByText('First Project')).not.toBeInTheDocument()

      fireEvent.keyDown(document, { key: 'ArrowDown' })
      fireEvent.keyDown(document, { key: 'Enter' })
      expect(mockRouter.push).not.toHaveBeenCalled()

      await act(async () => {
        jest.advanceTimersByTime(300)
      })

      fireEvent.keyDown(document, { key: 'ArrowDown' })
      expect(() => {
        fireEvent.keyDown(document, { key: 'Enter' })
      }).not.toThrow()
      expect(mockRouter.push).not.toHaveBeenCalled()

      await act(async () => {
        resolveSecond({ hits: [], totalPages: 0 })
        await secondPromise
      })

      expect(screen.getByText(/No results found/)).toBeInTheDocument()
      expect(() => {
        fireEvent.keyDown(document, { key: 'Enter' })
      }).not.toThrow()
      expect(mockRouter.push).not.toHaveBeenCalled()
    } finally {
      jest.useRealTimers()
    }
  })

  test('clears suggestions when search query becomes empty', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    await userEvent.clear(input)

    await waitFor(() => {
      expect(screen.getByText(EMPTY_STATE_EXAMPLES)).toBeInTheDocument()
    })
    expect(screen.queryByText('Test Project')).not.toBeInTheDocument()
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  test('navigates to organization page when clicking an organization suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'organizations') {
        return Promise.resolve({
          hits: [{ key: 'test-org', login: 'test-org-login', name: 'Test Org' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Org')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test Org'))

    expect(mockRouter.push).toHaveBeenCalledWith('/organizations/test-org-login')
  })

  test('keyboard navigation: ArrowDown, ArrowUp, and Enter', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [
            { key: 'proj-1', name: 'Project 1' },
            { key: 'proj-2', name: 'Project 2' },
          ],
          totalPages: 1,
        })
      }
      if (index === 'users') {
        return Promise.resolve({
          hits: [{ key: 'user-1', name: 'User 1' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Project 1')).toBeInTheDocument()
      expect(screen.getByText('User 1')).toBeInTheDocument()
    })

    fireEvent.keyDown(document, { key: 'ArrowDown' })
    fireEvent.keyDown(document, { key: 'ArrowDown' })
    fireEvent.keyDown(document, { key: 'ArrowDown' })
    fireEvent.keyDown(document, { key: 'ArrowDown' })
    fireEvent.keyDown(document, { key: 'ArrowUp' })
    fireEvent.keyDown(document, { key: 'ArrowUp' })
    fireEvent.keyDown(document, { key: 'ArrowUp' })
    fireEvent.keyDown(document, { key: 'Enter' })

    expect(mockRouter.push).toHaveBeenCalledWith('/projects/proj-1')
  })

  test('focus trap works correctly within the modal', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'proj-1', name: 'Project 1' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Project 1')).toBeInTheDocument()
    })

    const algoliaLink = screen.getByLabelText('Search by Algolia (opens in a new tab)')
    expect(algoliaLink).not.toBe(input)

    input.focus()
    expect(document.activeElement).toBe(input)

    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(algoliaLink)

    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(input)
  })

  test('focus trap handles multiple tab events to loop focus', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [
            { key: 'proj-1', name: 'Project 1' },
            { key: 'proj-2', name: 'Project 2' },
          ],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Project 2')).toBeInTheDocument()
    })

    const dialog = screen.getByRole('dialog')
    const focusable = Array.from(
      dialog.querySelectorAll<HTMLElement>('input, button, a, [tabindex]:not([tabindex="-1"])')
    ).filter((el) => el.getAttribute('tabindex') !== '-1')

    expect(focusable.length).toBeGreaterThanOrEqual(3)

    const first = focusable[0]
    const middle = focusable[1]
    const last = focusable.at(-1)!
    expect(first).not.toBe(last)

    first.focus()
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(last)

    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(first)

    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(last)

    middle.focus()
    expect(fireEvent.keyDown(document, { key: 'Tab' })).toBe(true)
    expect(document.activeElement).toBe(middle)
  })

  test('handles suggestion keyboard events (Space / Enter)', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'proj-1', name: 'Project 1' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Project 1')).toBeInTheDocument()
    })

    const suggestionBtn = screen.getByText('Project 1').closest('button')!

    // Press space
    fireEvent.keyDown(suggestionBtn, { key: ' ' })
    expect(mockRouter.push).toHaveBeenCalledWith('/projects/proj-1')
  })

  test('navigates between suggestion groups with ArrowDown and ArrowUp', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'chapters') {
        return Promise.resolve({ hits: [{ key: 'ch1', name: 'Chapter One' }], totalPages: 1 })
      }
      if (index === 'projects') {
        return Promise.resolve({ hits: [{ key: 'pr1', name: 'Project One' }], totalPages: 1 })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Chapter One')).toBeInTheDocument()
      expect(screen.getByText('Project One')).toBeInTheDocument()
    })

    fireEvent.keyDown(input, { key: 'ArrowDown' })
    fireEvent.keyDown(input, { key: 'ArrowDown' })

    const projectButton = screen.getByText('Project One').closest('li')
    expect(projectButton).toHaveClass('bg-blue-50')

    fireEvent.keyDown(input, { key: 'ArrowUp' })

    const chapterButton = screen.getByText('Chapter One').closest('li')
    expect(chapterButton).toHaveClass('bg-blue-50')
  })

  test('traps focus with Tab and Shift+Tab inside the search overlay', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')

    input.focus()
    expect(document.activeElement).toBe(input)

    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })

    expect(document.activeElement).toBe(input)
  })

  test('selects a suggestion with keyboard Enter key on the button', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    const suggestionButton = screen.getByText('Test Project').closest('button')
    fireEvent.keyDown(suggestionButton!, { key: 'Enter' })

    await waitFor(() => {
      expect(mockRouter.push).toHaveBeenCalledWith('/projects/test-project')
    })
  })

  test('persists selected suggestion to localStorage across a remount', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'projects') {
        return Promise.resolve({
          hits: [{ key: 'test-project', name: 'Test Project' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('Test Project'))

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
  })

  test('saves organization login to recent searches when selecting a suggestion without a name', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockImplementation((index: string) => {
      if (index === 'organizations') {
        return Promise.resolve({
          hits: [{ key: 'test-org', login: 'test-org-login' }],
          totalPages: 1,
        })
      }
      return Promise.resolve({ hits: [], totalPages: 0 })
    })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'test')

    await waitFor(() => {
      expect(screen.getByText('test-org-login')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('test-org-login'))

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
      expect(screen.getByText('test-org-login')).toBeInTheDocument()
    })
  })

  test('saves typed query to recent searches when pressing Enter without selecting a suggestion', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'japan')

    fireEvent.keyDown(input, { key: 'Enter' })

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
      expect(screen.getByText('japan')).toBeInTheDocument()
    })
  })

  test('saves a query containing spaces to recent searches on Enter', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'OWASP JAPAN')
    fireEvent.keyDown(input, { key: 'Enter' })

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
      expect(screen.getByText('OWASP JAPAN')).toBeInTheDocument()
    })
  })

  test('does not save an invalid query to recent searches on Enter', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'React.JS')
    fireEvent.keyDown(input, { key: 'Enter' })

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText(EMPTY_STATE_EXAMPLES)).toBeInTheDocument()
    })
    expect(screen.queryByText('Recent Searches')).not.toBeInTheDocument()
    expect(screen.queryByText('React.JS')).not.toBeInTheDocument()
  })

  test('sends a GA event when typing a valid non-empty query', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'security')

    await waitFor(() => {
      expect(sendGAEvent).toHaveBeenCalledWith(expect.objectContaining({ event: 'globalSearch' }))
    })
  })

  test('stops searching state when the query is cleared while typing', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'security')

    await waitFor(() => {
      expect(fetchAlgoliaData).toHaveBeenCalled()
    })

    await userEvent.clear(input)

    await waitFor(() => {
      expect(screen.queryByText('Searching...')).not.toBeInTheDocument()
    })
  })

  test('re-runs search when clicking a recent search item', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'japan')
    fireEvent.keyDown(input, { key: 'Enter' })

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
    })

    ;(fetchAlgoliaData as jest.Mock).mockClear()

    fireEvent.click(screen.getByText('japan'))

    await waitFor(() => {
      expect(fetchAlgoliaData).toHaveBeenCalledWith(
        expect.anything(),
        'japan',
        expect.anything(),
        expect.anything()
      )
    })
  })

  test('shows empty state examples when there is no query and no recent searches', async () => {
    localStorage.clear()
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText(EMPTY_STATE_EXAMPLES)).toBeInTheDocument()
    })
  })

  test('removes a recent search from the list', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })

    const { unmount } = render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    const input = screen.getByPlaceholderText('Search the OWASP community...')
    await userEvent.type(input, 'japan')

    fireEvent.keyDown(input, { key: 'Enter' })

    unmount()

    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
      expect(screen.getByText('japan')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByLabelText('Remove japan from recent searches'))

    await waitFor(() => {
      expect(screen.queryByText('japan')).not.toBeInTheDocument()
    })
  })

  test('keeps only the most recent 5 searches', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })
    render(<GlobalSearch />)
    fireEvent.click(screen.getByLabelText('Open search'))
    const input = screen.getByPlaceholderText('Search the OWASP community...')

    const queries = ['one', 'two', 'three', 'four', 'five', 'six']
    for (const q of queries) {
      await userEvent.clear(input)
      await userEvent.type(input, q)
      fireEvent.keyDown(input, { key: 'Enter' })
    }

    fireEvent.click(screen.getByLabelText('Clear search'))

    await waitFor(() => {
      expect(screen.getByText('Recent Searches')).toBeInTheDocument()
    })

    const recentSearchButtons = screen.getAllByRole('button', {
      name: /^(two|three|four|five|six)$/,
    })
    expect(recentSearchButtons).toHaveLength(5)

    const labels = recentSearchButtons.map((btn) => btn.textContent)
    expect(labels).toEqual(['six', 'five', 'four', 'three', 'two'])

    expect(screen.queryByText('one')).not.toBeInTheDocument()
  })
})
