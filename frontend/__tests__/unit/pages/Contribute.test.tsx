import { mockContributeData } from '@mockData/mockContributeData'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { useRouter } from 'next/navigation'
import { render } from 'wrappers/testUtil'
import ContributePage from 'app/contribute/page'
import { fetchAlgoliaData } from 'server/fetchAlgoliaData'

jest.mock('server/fetchAlgoliaData', () => ({
  fetchAlgoliaData: jest.fn(),
}))

jest.mock('components/Pagination', () =>
  jest.fn(({ currentPage, onPageChange, totalPages }) =>
    totalPages > 1 ? (
      <div>
        <button onClick={() => onPageChange(currentPage + 1)}>Next Page</button>
      </div>
    ) : null
  )
)

jest.mock('@/components/MarkdownWrapper', () => {
  return ({ content, className }: { content: string; className?: string }) => (
    <div
      className={`md-wrapper ${className || ''}`}
      dangerouslySetInnerHTML={{ __html: content }}
    />
  )
})

const mockRouter = {
  push: jest.fn(),
}

jest.mock('next/navigation', () => ({
  ...jest.requireActual('next/navigation'),
  useRouter: jest.fn(() => mockRouter),
  useSearchParams: () => new URLSearchParams(),
}))

describe('Contribute Component', () => {
  let mockRouter: { push: jest.Mock }
  beforeEach(() => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue(mockContributeData)
    mockRouter = { push: jest.fn() }
    ;(useRouter as jest.Mock).mockReturnValue(mockRouter)
  })

  afterEach(() => {
    jest.clearAllMocks()
  })

  test('renders skeleton initially', async () => {
    render(<ContributePage />)
    await waitFor(() => {
      const skeletonLoaders = screen.getAllByRole('status')
      expect(skeletonLoaders.length).toBeGreaterThan(0)
    })
  })

  test('renders contribute data correctly', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 1,
    })
    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Contribution 1')).toBeInTheDocument()
    })
    expect(screen.getByText('This is a summary of Contribution 1')).toBeInTheDocument()
    const viewButton = screen.getByText('Read More')
    expect(viewButton).toBeInTheDocument()
  })

  test('displays "No issues found" when there are no issues', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      issues: [],
      totalPages: 0,
    })
    render(<ContributePage />)
    await waitFor(() => {
      expect(screen.getByText('No issues found')).toBeInTheDocument()
    })
  })

  test('handles page change correctly when there are multiple pages', async () => {
    window.scrollTo = jest.fn()
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 4,
    })
    render(<ContributePage />)
    await waitFor(() => {
      const nextPageButton = screen.getByText('Next Page')
      fireEvent.click(nextPageButton)
    })
    expect(window.scrollTo).toHaveBeenCalledWith({
      top: 0,
      behavior: 'auto',
    })
  })

  test('handles pagination for first page', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockContributeData.issues,
      totalPages: 2,
      currentPage: 1,
    })
    render(<ContributePage />)
    await waitFor(() => {
      expect(screen.getByText('Next Page')).toBeInTheDocument()
    })
  })

  test('handles pagination for last page', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      totalPages: 2,
      currentPage: 2,
    })
    render(<ContributePage />)
    await waitFor(() => {
      expect(screen.queryByText('Next Page')).not.toBeInTheDocument()
    })
  })

  test('does not render pagination when there is only one page', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      totalPages: 1,
    })
    render(<ContributePage />)
    await waitFor(() => {
      expect(screen.queryByText('Next Page')).not.toBeInTheDocument()
    })
  })

  test('handles search functionality', async () => {
    render(<ContributePage />)

    await waitFor(() => {
      const searchInputs = screen.getAllByPlaceholderText('Search for issues...')
      const visibleInput = searchInputs.find((input) => {
        const closest =
          input.closest(String.raw`.md\:hidden`) || input.closest(String.raw`.md\:flex`)
        return closest ? globalThis.getComputedStyle(closest).display !== 'none' : true
      })
      expect(visibleInput).toBeDefined()
      expect(visibleInput).toBeVisible()
      fireEvent.change(visibleInput, { target: { value: '' } })
    })

    expect(fetchAlgoliaData).toHaveBeenCalledWith(
      'issues',
      '',
      1,
      undefined,
      [],
      expect.any(AbortSignal)
    )
  })

  test('handles error states in card rendering', async () => {
    const mockErrorIssue = {
      ...mockContributeData,
      issues: [
        {
          title: null,
          summary: undefined,
          hint: '',
        },
      ],
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue(mockErrorIssue)

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.queryByText('Read More')).not.toBeInTheDocument()
    })
  })

  test('renders SubmitButton correctly', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 1,
    })
    render(<ContributePage />)

    await waitFor(() => {
      const readMoreButton = screen.getByText('Read More')
      expect(readMoreButton).toBeInTheDocument()
    })
  })

  test('opens modal when SubmitButton is clicked', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 1,
    })
    render(<ContributePage />)

    await waitFor(() => {
      const readMoreButton = screen.getByText('Read More')
      fireEvent.click(readMoreButton)
    })

    await waitFor(() => {
      const modalTitle = screen.getByText('Close')
      expect(modalTitle).toBeInTheDocument()
    })
  })

  test('closes modal when close button is clicked', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 1,
    })
    render(<ContributePage />)

    await waitFor(() => {
      const readMoreButton = screen.getByText('Read More')
      fireEvent.click(readMoreButton)
    })

    await waitFor(() => {
      const closeButton = screen.getByText('Close')
      fireEvent.click(closeButton)
    })

    // After closing, the Read More button should be visible again
    expect(screen.getByText('Read More')).toBeInTheDocument()
  })

  test('renders View Issue button in modal', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      ...mockContributeData,
      hits: mockContributeData.issues,
      totalPages: 1,
    })
    render(<ContributePage />)

    await waitFor(() => {
      const readMoreButton = screen.getByText('Read More')
      fireEvent.click(readMoreButton)
    })

    await waitFor(() => {
      const viewIssueButton = screen.getByText('View Issue')
      expect(viewIssueButton).toBeInTheDocument()
    })
  })

  test('renders issue card without objectID (uses url fallback)', async () => {
    const issueWithoutObjectID = {
      ...mockContributeData.issues[0],
      objectID: undefined,
      url: 'https://github.com/test/issue/1',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [issueWithoutObjectID],
      totalPages: 1,
    })

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Contribution 1')).toBeInTheDocument()
    })
  })

  test('renders issue card without summary (shows empty-state text)', async () => {
    const issueWithoutSummary = {
      ...mockContributeData.issues[0],
      summary: undefined,
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [issueWithoutSummary],
      totalPages: 1,
    })

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Contribution 1')).toBeInTheDocument()
    })
    expect(screen.getAllByText('No summary available yet.').length).toBeGreaterThan(0)
  })

  test('renders issue card with null objectID (uses url fallback)', async () => {
    const issueWithNullObjectID = {
      ...mockContributeData.issues[0],
      objectID: null,
      url: 'https://github.com/test/issue/2',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [issueWithNullObjectID],
      totalPages: 1,
    })

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Contribution 1')).toBeInTheDocument()
    })
  })

  test('renders issue card with null summary (shows empty-state text)', async () => {
    const issueWithNullSummary = {
      ...mockContributeData.issues[0],
      summary: null,
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [issueWithNullSummary],
      totalPages: 1,
    })

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Contribution 1')).toBeInTheDocument()
    })
    expect(screen.getAllByText('No summary available yet.').length).toBeGreaterThan(0)
  })

  test('shows body fallback wording and hides empty hint in modal', async () => {
    const issueWithBodyFallback = {
      ...mockContributeData.issues[0],
      hint: '',
      isSummaryGenerated: false,
      summary: 'Truncated issue description',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [issueWithBodyFallback],
      totalPages: 1,
    })

    render(<ContributePage />)

    await waitFor(() => {
      expect(screen.getByText('Read More')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByText('Read More'))

    await waitFor(() => {
      expect(
        screen.getByText('Showing the issue description until an AI summary is available')
      ).toBeInTheDocument()
    })
    expect(
      screen.queryByText(
        'The issue summary and the recommended steps to address it have been generated by AI'
      )
    ).not.toBeInTheDocument()
    expect(screen.queryByText('How to tackle it')).not.toBeInTheDocument()
  })
})
