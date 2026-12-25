import { mockChapterData } from '@mockData/mockChapterData'
import { fireEvent, screen, waitFor } from '@testing-library/react'

import { useRouter, useSearchParams } from 'next/navigation'
import { render } from 'wrappers/testUtil'
import ChaptersPage from 'app/chapters/page'
import { AppError, handleAppError } from 'app/global-error'
import { fetchAlgoliaData } from 'server/fetchAlgoliaData'

jest.mock('app/global-error', () => ({
  ...jest.requireActual('app/global-error'),
  handleAppError: jest.fn(),
}))

jest.mock('server/fetchAlgoliaData', () => ({
  fetchAlgoliaData: jest.fn(),
}))

jest.mock('@apollo/client/react', () => ({
  ...jest.requireActual('@apollo/client/react'),
  useQuery: jest.fn(() => ({
    data: { chapterCountries: ['Japan', 'United States'] },
    loading: false,
  })),
}))

const mockRouter = {
  push: jest.fn(),
}

jest.mock('next/navigation', () => ({
  ...jest.requireActual('next/navigation'),
  useRouter: jest.fn(() => mockRouter),
  useSearchParams: jest.fn(() => new URLSearchParams()),
}))

jest.mock('components/ChapterMapWrapper', () => {
  return function MockChapterMap({ geoLocData }: { geoLocData: { name: string }[] }) {
    const names = geoLocData.map((chapter) => chapter.name)
    return <div data-testid="chapter-map">Map: {names.join(', ')}</div>
  }
})

jest.mock('components/Pagination', () =>
  jest.fn(({ currentPage, onPageChange }) => (
    <div>
      <button onClick={() => onPageChange(1)}>First Page</button>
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

describe('ChaptersPage Component', () => {
  let mockRouter: { push: jest.Mock }
  beforeEach(() => {
    jest.spyOn(window, 'scrollTo').mockImplementation(() => {})
    jest.mocked(useSearchParams).mockReturnValue(new URLSearchParams() as never)
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockChapterData.chapters,
      totalPages: 2,
    })
    mockRouter = { push: jest.fn() }
    ;(useRouter as jest.Mock).mockReturnValue(mockRouter)
  })

  afterEach(() => {
    jest.restoreAllMocks()
    jest.clearAllMocks()
  })

  test('renders skeleton initially', async () => {
    render(<ChaptersPage />)
    await waitFor(() => {
      const skeletonLoaders = screen.getAllByRole('status')
      expect(skeletonLoaders.length).toBeGreaterThan(0)
    })
  })

  test('renders chapter data correctly', async () => {
    render(<ChaptersPage />)
    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
    expect(screen.getByText('This is a summary of Chapter 1.')).toBeInTheDocument()
    const viewButton = screen.getByText('View Details')
    expect(viewButton).toBeInTheDocument()
  })

  test('reports a map request failure while still rendering the chapter list', async () => {
    const error = new AppError(503, 'Search service error')
    jest.mocked(fetchAlgoliaData).mockImplementation(async (_index, _query, _page, hitsPerPage) => {
      if (hitsPerPage === 1000) {
        throw error
      }

      return { hits: mockChapterData.chapters, totalPages: 1 }
    })

    render(<ChaptersPage />)

    expect(await screen.findByText('Chapter 1')).toBeInTheDocument()
    expect(handleAppError).toHaveBeenCalledWith(error)
  })

  test('displays "No chapters found" when there are no chapters', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({ hits: [], totalPages: 0 })
    render(<ChaptersPage />)
    await waitFor(() => {
      expect(screen.getByText('No chapters found')).toBeInTheDocument()
    })
  })

  test('handles page change correctly', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockChapterData.chapters,
      totalPages: 2,
    })
    render(<ChaptersPage />)
    await waitFor(() => {
      const nextPageButton = screen.getByText('Next Page')
      fireEvent.click(nextPageButton)
    })
    expect(window.scrollTo).toHaveBeenCalledWith({
      top: 0,
      behavior: 'auto',
    })
  })

  test('renders SearchBar, data, and pagination component concurrently after data is loaded', async () => {
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockChapterData.chapters,
      totalPages: 2,
    })
    render(<ChaptersPage />)

    const skeletonLoaders = screen.getAllByRole('status')
    await waitFor(() => {
      expect(skeletonLoaders.length).toBeGreaterThan(0)
      expect(screen.queryByText('Next Page')).not.toBeInTheDocument()
    })
    await waitFor(() => {
      const searchInputs = screen.getAllByPlaceholderText('Search for chapters...')
      expect(searchInputs.length).toBeGreaterThan(0)
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
      expect(screen.getByText('Next Page')).toBeInTheDocument()
    })

    expect(screen.queryByTestId('status')).not.toBeInTheDocument()
  })
  test('opens  window on View Details button click', async () => {
    render(<ChaptersPage />)

    await waitFor(() => {
      const contributeButton = screen.getByText('View Details')
      expect(contributeButton).toBeInTheDocument()
      fireEvent.click(contributeButton)
    })

    //suppose index_key is chapter_1
    expect(mockRouter.push).toHaveBeenCalledWith('/chapters/chapter_1')

    // Clean up the mock
    jest.restoreAllMocks()
  })

  test('detail links are clickable and navigate correctly', async () => {
    render(<ChaptersPage />)

    await waitFor(() => {
      const detailLinks = screen.getAllByText('View Details')
      expect(detailLinks.length).toBeGreaterThan(0)

      for (const [index, link] of detailLinks.entries()) {
        fireEvent.click(link)
        expect(mockRouter.push).toHaveBeenCalledWith(`/chapters/chapter_${index + 1}`)
      }
    })
  })

  test.each([2, 3])('maps sorted page %i then restores the overview', async (page) => {
    const params = new URLSearchParams({ page: String(page), sortBy: 'created_at', order: 'desc' })
    jest.mocked(useSearchParams).mockReturnValue(params as never)
    const fetchChapters = jest.mocked(fetchAlgoliaData)
    fetchChapters.mockImplementation(async (index, _, requestedPage) => ({
      hits:
        index === 'chapters_created_at_desc'
          ? [{ ...mockChapterData.chapters[0], name: `Sorted chapter ${requestedPage}` }]
          : mockChapterData.chapters,
      totalPages: 3,
    }))

    render(<ChaptersPage />)

    const title = `Sorted chapter ${page}`
    expect(await screen.findByText(title)).toBeInTheDocument()
    expect(screen.getByTestId('chapter-map')).toHaveTextContent(title)
    expect(fetchChapters.mock.calls.map(([index]) => index)).not.toContain('chapters')

    fireEvent.click(screen.getByText('First Page'))

    expect(await screen.findByText('Sorted chapter 1')).toBeInTheDocument()
    expect(await screen.findByText('Map: Chapter 1')).toBeInTheDocument()
    expect(fetchChapters).toHaveBeenCalledWith('chapters', '', 1, 1000, [])
  })

  test('uses chapters data for map when searchQuery is present', async () => {
    const searchParams = new URLSearchParams('q=test')
    jest.mocked(useSearchParams).mockReturnValue(searchParams as never)
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: mockChapterData.chapters,
      totalPages: 2,
    })

    render(<ChaptersPage />)

    // When searchQuery is present, chapters data should be used for the map instead of geoLocData
    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
  })

  test('renders chapter card without relatedUrls', async () => {
    const chapterWithoutUrls = {
      ...mockChapterData.chapters[0],
      relatedUrls: undefined,
      key: 'chapter_no_urls',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [chapterWithoutUrls],
      totalPages: 1,
    })

    render(<ChaptersPage />)

    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
  })

  test('renders chapter card without objectID (uses key fallback)', async () => {
    const chapterWithoutObjectID = {
      ...mockChapterData.chapters[0],
      objectID: undefined,
      key: 'chapter_no_objectid',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [chapterWithoutObjectID],
      totalPages: 1,
    })

    render(<ChaptersPage />)

    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
  })

  test('renders chapter card without summary (uses empty string fallback)', async () => {
    const chapterWithoutSummary = {
      ...mockChapterData.chapters[0],
      summary: undefined,
      key: 'chapter_no_summary',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [chapterWithoutSummary],
      totalPages: 1,
    })

    render(<ChaptersPage />)

    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
  })

  test('filters out inactive chapters', async () => {
    const activeChapter = {
      ...mockChapterData.chapters[0],
      name: 'Active Chapter',
      key: 'active_chapter',
      isActive: true,
    }
    const inactiveChapter = {
      ...mockChapterData.chapters[0],
      name: 'Inactive Chapter',
      key: 'inactive_chapter',
      isActive: false,
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [activeChapter, inactiveChapter],
      totalPages: 1,
    })

    render(<ChaptersPage />)

    await waitFor(() => {
      expect(screen.getByText('Active Chapter')).toBeInTheDocument()
    })
    expect(screen.queryByText('Inactive Chapter')).not.toBeInTheDocument()
  })

  test('renders chapter with null relatedUrls', async () => {
    const chapterWithNullUrls = {
      ...mockChapterData.chapters[0],
      relatedUrls: null,
      key: 'chapter_null_urls',
    }
    ;(fetchAlgoliaData as jest.Mock).mockResolvedValue({
      hits: [chapterWithNullUrls],
      totalPages: 1,
    })

    render(<ChaptersPage />)

    await waitFor(() => {
      expect(screen.getByText('Chapter 1')).toBeInTheDocument()
    })
  })
})
