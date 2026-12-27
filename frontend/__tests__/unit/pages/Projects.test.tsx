import mockProjectData from '@mockData/mockProjectData'
import { act, waitFor, screen, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRouter, useSearchParams } from 'next/navigation'
import { render } from 'wrappers/testUtil'
import ProjectsPage from 'app/projects/page'
import { fetchAlgoliaData } from 'server/fetchAlgoliaData'

jest.mock('next/navigation', () => ({
  ...jest.requireActual('next/navigation'),
  useRouter: jest.fn(),
  useParams: () => ({ userKey: 'test-user' }),
  useSearchParams: jest.fn(),
}))

jest.mock('server/fetchAlgoliaData', () => ({
  fetchAlgoliaData: jest.fn(),
}))

jest.mock('components/Pagination', () =>
  jest.fn(({ currentPage, onPageChange }) => (
    <div>
      <button onClick={() => onPageChange(currentPage + 1)}>Next Page</button>
    </div>
  ))
)

jest.mock('@/components/MarkdownWrapper', () => {
  return ({ content, className }: { content: string; className?: string }) => (
    <div
      className={`md-wrapper ${className || ''}`}
      dangerouslySetInnerHTML={{ __html: content }}
    />
  )
})

jest.mock('components/SubscribeButton', () => {
  return function MockSubscribeButton() {
    return <button data-testid="subscribe-button">Subscribe</button>
  }
})

describe('ProjectPage Component', () => {
  let mockRouter: { push: jest.Mock }
  beforeEach(() => {
    jest.mocked(fetchAlgoliaData).mockReset().mockResolvedValue({
      hits: mockProjectData.projects,
      totalPages: 2,
    })
    ;(useSearchParams as jest.Mock).mockReturnValue(new URLSearchParams())
    mockRouter = {
      push: jest.fn((href: string) => {
        if (href.startsWith('?')) {
          ;(useSearchParams as jest.Mock).mockReturnValue(new URLSearchParams(href))
        }
      }),
    }
    ;(useRouter as jest.Mock).mockReturnValue(mockRouter)
  })

  afterEach(() => {
    jest.useRealTimers()
    jest.clearAllMocks()
  })

  test('renders skeleton initially', async () => {
    render(<ProjectsPage />)
    await waitFor(() => {
      const skeletonLoaders = screen.getAllByRole('status')
      expect(skeletonLoaders.length).toBeGreaterThan(0)
    })
  })

  test('renders SearchBar, data, and pagination component concurrently after data is loaded', async () => {
    window.scrollTo = jest.fn()
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockProjectData.projects,
      totalPages: 2,
    })

    render(<ProjectsPage />)

    const skeletonLoaders = screen.getAllByRole('status')
    await waitFor(() => {
      expect(skeletonLoaders.length).toBeGreaterThan(0)
      expect(screen.queryByText('Next Page')).not.toBeInTheDocument()
    })
    await waitFor(() => {
      const searchInputs = screen.getAllByPlaceholderText('Search for projects...')
      const visibleInput = searchInputs.find((input) => {
        const closest =
          input.closest(String.raw`.md\:hidden`) || input.closest(String.raw`.md\:flex`)
        return closest ? globalThis.getComputedStyle(closest).display !== 'none' : true
      })
      expect(visibleInput).toBeDefined()
      expect(visibleInput).toBeVisible()
      expect(screen.getByText('Project 1')).toBeInTheDocument()
      expect(screen.getByText('Next Page')).toBeInTheDocument()
    })

    expect(screen.queryByTestId('status')).not.toBeInTheDocument()
  })

  test('renders project data correctly', async () => {
    render(<ProjectsPage />)
    await waitFor(() => {
      expect(screen.getByText('Project 1')).toBeInTheDocument()
    })

    expect(screen.getByText('This is a summary of Project 1.')).toBeInTheDocument()

    const viewButton = screen.getByText('View Details')
    expect(viewButton).toBeInTheDocument()
  })

  test('displays "No projects found" when there are no projects', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [],
      totalPages: 0,
    })
    render(<ProjectsPage />)
    await waitFor(() => {
      expect(screen.getByText('No projects found')).toBeInTheDocument()
    })
  })

  test('replaces previous results with an error when a new project search fails', async () => {
    jest.useFakeTimers()
    render(<ProjectsPage />)

    expect(await screen.findByText('Project 1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next Page' })).toBeInTheDocument()

    const searchInput = screen.getByPlaceholderText('Search for projects...')
    ;(fetchAlgoliaData as jest.Mock).mockRejectedValueOnce(new Error('Search service error'))
    fireEvent.change(searchInput, { target: { value: 'failed search' } })
    await act(async () => {
      await jest.advanceTimersByTimeAsync(750)
    })

    expect(screen.getByRole('alert')).toHaveTextContent('Project search failed. Please try again.')
    expect(mockRouter.push).toHaveBeenCalledWith('?q=failed+search')
    expect(fetchAlgoliaData).toHaveBeenNthCalledWith(
      2,
      'projects',
      'failed search',
      1,
      undefined,
      [],
      expect.any(AbortSignal)
    )
    expect(screen.queryByText('Project 1')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next Page' })).not.toBeInTheDocument()
    expect(screen.queryByText('No projects found')).not.toBeInTheDocument()

    ;(fetchAlgoliaData as jest.Mock).mockResolvedValueOnce({ hits: [], totalPages: 0 })
    fireEvent.change(searchInput, { target: { value: 'empty search' } })
    await act(async () => {
      await jest.advanceTimersByTimeAsync(750)
    })

    expect(screen.getByText('No projects found')).toBeInTheDocument()
    expect(fetchAlgoliaData).toHaveBeenNthCalledWith(
      3,
      'projects',
      'empty search',
      1,
      undefined,
      [],
      expect.any(AbortSignal)
    )
    expect(screen.queryByText('Project search failed. Please try again.')).not.toBeInTheDocument()
  })

  test('allows switching back to Relevancy after sorting by Stars fails', async () => {
    const user = userEvent.setup()
    render(<ProjectsPage />)

    expect(await screen.findByText('Project 1')).toBeInTheDocument()
    ;(fetchAlgoliaData as jest.Mock).mockRejectedValueOnce(new Error('Search service error'))
    await user.click(screen.getByRole('button', { name: /Sort by/i }))
    await user.click(await screen.findByRole('option', { name: 'Stars' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Project search failed.')
    expect(fetchAlgoliaData).toHaveBeenLastCalledWith(
      'projects_stars_count_desc',
      '',
      1,
      undefined,
      [],
      expect.any(AbortSignal)
    )
    expect(screen.queryByText('Project 1')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next Page' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Sort by/i }))
    await user.click(await screen.findByRole('option', { name: 'Relevancy' }))

    expect(await screen.findByText('Project 1')).toBeInTheDocument()
    expect(fetchAlgoliaData).toHaveBeenLastCalledWith(
      'projects',
      '',
      1,
      undefined,
      [],
      expect.any(AbortSignal)
    )
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next Page' })).toBeInTheDocument()
  })

  test('handles page change correctly', async () => {
    window.scrollTo = jest.fn()
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockProjectData.projects,
      totalPages: 2,
    })
    render(<ProjectsPage />)
    await waitFor(() => {
      const nextPageButton = screen.getByText('Next Page')
      fireEvent.click(nextPageButton)
    })
    expect(window.scrollTo).toHaveBeenCalledWith({
      top: 0,
      behavior: 'auto',
    })
  })

  test('opens  window on View Details button click', async () => {
    render(<ProjectsPage />)

    await waitFor(() => {
      const contributeButton = screen.getByRole('button', { name: 'View Details' })
      expect(contributeButton).toBeInTheDocument()
      fireEvent.click(contributeButton)
    })
    //suppose index_key is project_1
    expect(mockRouter.push).toHaveBeenCalledWith('/projects/project_1')

    // Clean up the mock
    jest.restoreAllMocks()
  })

  test('detail links are clickable and navigate correctly', async () => {
    render(<ProjectsPage />)

    await waitFor(() => {
      const detailLinks = screen.getAllByRole('button', { name: /View Details/i })
      expect(detailLinks.length).toBeGreaterThan(0)

      for (const [index, link] of detailLinks.entries()) {
        fireEvent.click(link)
        expect(mockRouter.push).toHaveBeenCalledWith(`/projects/project_${index + 1}`)
      }
    })

    jest.restoreAllMocks()
  })

  test('handles project with null key gracefully', async () => {
    const projectWithNullKey = {
      ...mockProjectData.projects[0],
      key: null,
      name: 'Project Without Key',
      isActive: true,
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [projectWithNullKey],
      totalPages: 1,
    })

    render(<ProjectsPage />)

    await waitFor(() => {
      expect(screen.getByText('Project Without Key')).toBeInTheDocument()
    })
  })

  test('handles project with null summary gracefully', async () => {
    const projectWithNullSummary = {
      ...mockProjectData.projects[0],
      summary: null,
      name: 'Project Without Summary',
      isActive: true,
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [projectWithNullSummary],
      totalPages: 1,
    })

    render(<ProjectsPage />)

    await waitFor(() => {
      expect(screen.getByText('Project Without Summary')).toBeInTheDocument()
    })
  })
})
