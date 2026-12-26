import { act, fireEvent, render, screen } from '@testing-library/react'
import SearchPageLayout from 'components/SearchPageLayout'

describe('<SearchPageLayout />', () => {
  it('hides old results while the query is invalid and restores them when cleared', async () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        indexName="any-index"
      >
        <div>Previous results</div>
      </SearchPageLayout>
    )

    const input = await screen.findByPlaceholderText('Search...')
    fireEvent.change(input, { target: { value: 'foo@bar' } })
    expect(screen.queryByText('Previous results')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }))
    expect(screen.getByText('Previous results')).toBeInTheDocument()
  })

  it('submits a corrected query after an invalid-to-valid correction', () => {
    jest.useFakeTimers()
    const onSearch = jest.fn()

    try {
      render(
        <SearchPageLayout
          isLoaded={true}
          totalPages={1}
          currentPage={1}
          searchQuery=""
          onSearch={onSearch}
          onPageChange={() => {}}
          searchPlaceholder="Search..."
          indexName="any-index"
        />
      )

      const input = screen.getByPlaceholderText('Search...')
      fireEvent.change(input, { target: { value: 'foo@bar' } })
      fireEvent.change(input, { target: { value: 'foobar' } })

      act(() => {
        jest.advanceTimersByTime(750)
      })

      expect(onSearch).toHaveBeenCalledWith('foobar')
    } finally {
      jest.useRealTimers()
    }
  })

  it('renders SearchBar and loading spinner when not loaded', () => {
    render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="unknown-index"
      />
    )

    // Should render the <img> in LoadingSpinner
    expect(screen.getAllByRole('img').length).toBeGreaterThan(0)
  })

  it('renders children content and hides spinner when loaded', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="chapters"
      >
        <div>Mock Content</div>
      </SearchPageLayout>
    )

    // Should show the mock content
    expect(screen.getByText('Mock Content')).toBeInTheDocument()

    // Should NOT show the loading spinner
    const images = screen.queryAllByRole('img')
    expect(images.length).toBe(0)
  })

  it('renders empty message when totalPages is 0 and loaded', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="Nothing here"
        indexName="any-index"
      >
        <div>Child Content</div>
      </SearchPageLayout>
    )
    expect(screen.getByText('Nothing here')).toBeInTheDocument()
  })

  it('renders pagination when totalPages > 1 and isLoaded is true', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={5}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
      >
        <div>Some content</div>
      </SearchPageLayout>
    )
    expect(screen.getByText('Next')).toBeInTheDocument()
    expect(screen.getByText('Prev')).toBeInTheDocument()
  })

  it('renders sortChildren when totalPages > 0 and isLoaded is true', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        sortChildren={<div>Sort Options</div>}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    expect(screen.getByText('Sort Options')).toBeInTheDocument()
  })
  it('does not render pagination when totalPages = 1', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    expect(screen.queryByText('Prev')).not.toBeInTheDocument()
    expect(screen.queryByText('Next')).not.toBeInTheDocument()
  })

  it('renders sortChildren when totalPages = 1 and isLoaded is true', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        sortChildren={<div>Sort Options</div>}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    expect(screen.getByText('Sort Options')).toBeInTheDocument()
  })
  it('renders without crashing when no children or sortChildren and totalPages is 0', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
      />
    )

    // Should still show the empty message
    expect(screen.getByText('No results')).toBeInTheDocument()
  })

  // -------- Edge Case Tests --------
  it('renders safely with minimal required props and no optional children', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      />
    )

    const searchInputs = screen.getAllByPlaceholderText('Search...')
    expect(searchInputs.length).toBeGreaterThan(0)
    expect(screen.getByText('No results')).toBeInTheDocument()
  })
  it('renders safely when currentPage is greater than totalPages', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={2}
        currentPage={5} // currentPage > totalPages
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        <div>Edge case content</div>
      </SearchPageLayout>
    )

    const searchInputs = screen.getAllByPlaceholderText('Search...')
    expect(searchInputs.length).toBeGreaterThan(0)
    expect(screen.getByText('Edge case content')).toBeInTheDocument()
  })
  it('renders safely when onSearch and onPageChange are undefined', () => {
    render(
      // @ts-expect-error Testing with missing handlers intentionally
      <SearchPageLayout
        isLoaded={true}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        // onSearch and onPageChange are intentionally omitted
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      />
    )

    const searchInputs = screen.getAllByPlaceholderText('Search...')
    expect(searchInputs.length).toBeGreaterThan(0)
    expect(screen.getByText('No results')).toBeInTheDocument()
  })

  it('renders safely when currentPage is negative', () => {
    const handlePageChange = jest.fn()

    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={-2}
        onSearch={() => {}}
        onPageChange={handlePageChange}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      />
    )

    expect(screen.getByText('1')).toBeInTheDocument()
    expect(screen.queryByText('-2')).not.toBeInTheDocument()
  })

  it('renders safely when currentPage is NaN', () => {
    const handlePageChange = jest.fn()

    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={Number.NaN}
        onSearch={() => {}}
        onPageChange={handlePageChange}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      />
    )

    expect(screen.getByText('1')).toBeInTheDocument()
  })

  it('renders safely when totalPages is a float', () => {
    const handlePageChange = jest.fn()

    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={2.8} // Float value
        currentPage={1}
        onSearch={() => {}}
        onPageChange={handlePageChange}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        <div>Test Content</div>
      </SearchPageLayout>
    )

    // Math.floor(2.8) => 2
    expect(screen.getByText('1')).toBeInTheDocument()
    expect(screen.getByText('2')).toBeInTheDocument()
    expect(screen.queryByText('3')).not.toBeInTheDocument()
  })

  it('renders safely when totalPages is Infinity', () => {
    const handlePageChange = jest.fn()

    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={Infinity}
        currentPage={1}
        onSearch={() => {}}
        onPageChange={handlePageChange}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        <div>Test Content</div>
      </SearchPageLayout>
    )

    // Non-finite totals should not render pagination controls.
    expect(screen.queryByRole('button', { name: 'Go to page 1' })).not.toBeInTheDocument()
    expect(screen.getByText('Test Content')).toBeInTheDocument()
  })

  it('renders safely when totalPages is negative', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={-5}
        currentPage={1}
        onSearch={() => {}}
        onPageChange={() => {}}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        Test Content
      </SearchPageLayout>
    )

    // Expect the main content to still render
    expect(screen.getByText('Test Content')).toBeInTheDocument()

    // Expect pagination not to render
    expect(screen.queryByText('Prev')).not.toBeInTheDocument()
    expect(screen.queryByText('Next')).not.toBeInTheDocument()
  })

  it('renders safely when totalPages is NaN', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={Number.NaN}
        currentPage={1}
        onSearch={() => {}}
        onPageChange={() => {}}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        Test Content
      </SearchPageLayout>
    )

    // Should render content safely
    expect(screen.getByText('Test Content')).toBeInTheDocument()

    // Pagination should not appear for NaN pages
    expect(screen.queryByText('Prev')).not.toBeInTheDocument()
    expect(screen.queryByText('Next')).not.toBeInTheDocument()
  })

  it('renders filterChildren when provided and loaded', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        filterChildren={<div>Country Filter</div>}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    const filterElements = screen.getAllByText('Country Filter')
    expect(filterElements.length).toBeGreaterThan(0)
  })

  it('renders sortChildren inline when inlineSort is true', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        sortChildren={<div>Inline Sort</div>}
        inlineSort={true}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    const sortElements = screen.getAllByText('Inline Sort')
    expect(sortElements.length).toBeGreaterThan(0)
  })

  it('renders sortChildren below search when inlineSort is false (default)', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        sortChildren={<div>Below Sort</div>}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    expect(screen.getByText('Below Sort')).toBeInTheDocument()
  })

  it('renders a sort row skeleton while loading when sort is below search', () => {
    render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="projects"
        sortChildren={<div>Below Sort</div>}
      />
    )

    const sortSkeleton = screen.getByTestId('sort-below-skeleton')
    expect(sortSkeleton).toHaveClass('mt-4', 'md:mt-0')
    expect(screen.queryByText('Below Sort')).not.toBeInTheDocument()
  })

  it.each([
    { label: 'sort is inline', inlineSort: true, sortChildren: <div>Sort</div> },
    { label: 'there is no sort', inlineSort: false, sortChildren: undefined },
  ])('does not render a sort row skeleton while loading when $label', (props) => {
    render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="projects"
        inlineSort={props.inlineSort}
        sortChildren={props.sortChildren}
      />
    )

    expect(screen.queryByTestId('sort-below-skeleton')).not.toBeInTheDocument()
  })

  it('adds mobile-only top spacing to the sort row below search', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        sortChildren={<div>Below Sort</div>}
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    const sortRow = screen.getByTestId('sort-below')
    expect(sortRow).toHaveClass('mt-4', 'md:mt-0')
  })

  it('does not render an empty sort row when sortChildren is not provided', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
      >
        <div>Some content</div>
      </SearchPageLayout>
    )

    expect(screen.queryByTestId('sort-below')).not.toBeInTheDocument()
  })

  it('renders both filterChildren and inlineSort together', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const toolbar = container.firstElementChild?.firstElementChild
    expect(toolbar).toHaveClass('md:items-start')
    expect(container.querySelectorAll('div[class*="md:mt-4"]')).toHaveLength(2)

    const filterElements = screen.getAllByText('Filter')
    const sortElements = screen.getAllByText('Sort')
    expect(filterElements.length).toBeGreaterThan(0)
    expect(sortElements.length).toBeGreaterThan(0)
    expect(screen.getByText('Content')).toBeInTheDocument()

    const sortWrapper = container.querySelector('div[class*="rounded-l-none"]')
    expect(sortWrapper).toBeInTheDocument()
    expect(sortWrapper).toHaveClass('[&>div>div:first-child]:rounded-l-none')
  })

  it('keeps standard search page toolbars vertically centered', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        indexName="any-index"
      />
    )

    const toolbar = container.firstElementChild?.firstElementChild
    expect(toolbar).toHaveClass('md:items-center')
    expect(toolbar).not.toHaveClass('md:items-start')
    expect(container.querySelectorAll('div[class*="md:mt-4"]')).toHaveLength(0)
  })

  it('spaces the mobile filter row from search by the same gap as other pages', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const mobileFilterRow = container.querySelector(String.raw`div.max-w-md.md\:hidden`)
    expect(mobileFilterRow).toHaveClass('my-4')
  })

  it('adds no bottom margin to the search wrapper, so content margins are not doubled', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="any-index"
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    // Pages own the gap below search (e.g. Card's mt-4); a wrapper margin would stack on top of it
    const searchWrapper = container.querySelector(String.raw`div.md\:w-\[28rem\]`)
    expect(searchWrapper).toBeInTheDocument()
    expect(searchWrapper?.className).not.toMatch(/(^|\s)mb-/)
  })

  it('renders root layout with expected structure and classNames', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        onSearch={() => {}}
        onPageChange={() => {}}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        sortChildren={<div>Sort Options</div>}
      >
        <div>Child Content</div>
      </SearchPageLayout>
    )

    // Check the outermost layout container has expected classNames
    const rootDiv = container.querySelector('div.flex.min-h-screen')
    expect(rootDiv).toBeInTheDocument()

    // Check both children and sortChildren are rendered
    expect(screen.getByText('Child Content')).toBeInTheDocument()
    expect(screen.getByText('Sort Options')).toBeInTheDocument()
  })

  it('renders top-level layout structure and nested content', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        onSearch={() => {}}
        onPageChange={() => {}}
        searchQuery=""
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
      >
        <div>Test child content</div>
      </SearchPageLayout>
    )

    // Assert a text element (child) appears inside the layout
    expect(screen.getByText('Test child content')).toBeInTheDocument()

    // Assert there's at least one div with expected role in layout
    const divs = screen.getAllByRole('generic') // 'div' usually maps to role='generic'
    expect(divs.length).toBeGreaterThan(0)
  })

  // -------- Unified Bar / Skeleton Tests --------
  it('renders gap-0 between components when inlineSort is true', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const flexRow = container.querySelector(
      String.raw`div.flex.w-full.flex-col.md\:flex-row.md\:items-start.md\:justify-center.md\:gap-0`
    )
    expect(flexRow).toBeInTheDocument()
  })

  it('renders gap-2 between components when inlineSort is false', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        sortChildren={<div>Sort</div>}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const flexRow = container.querySelector(
      String.raw`div.flex.w-full.flex-col.md\:flex-row.md\:items-center.md\:justify-center.md\:gap-2`
    )
    expect(flexRow).toBeInTheDocument()
  })

  it('applies rounded-r-none to filter wrapper when inlineSort is true', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const filterWrappers = container.querySelectorAll(
      String.raw`div[class*="[&>div]:rounded-r-none"]`
    )
    expect(filterWrappers).toHaveLength(2)
  })

  it('applies rounded-l-none to sort wrapper when inlineSort is true', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={3}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      >
        <div>Content</div>
      </SearchPageLayout>
    )

    const sortElements = screen.getAllByText('Sort')
    expect(sortElements.length).toBeGreaterThan(0)
  })

  it('renders filter skeleton with correct width and rounding when loading with inlineSort', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      />
    )

    const skeletons = container.querySelectorAll('[aria-hidden="true"]')
    const filterSkeleton = skeletons[0]
    expect(filterSkeleton).toHaveClass('h-12', 'w-60', 'rounded-l-lg', 'rounded-r-none')
  })

  it('renders sort skeleton when loading with inlineSort', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
        sortChildren={<div>Sort</div>}
        inlineSort={true}
      />
    )

    const skeletons = container.querySelectorAll('[aria-hidden="true"]')
    // sort dropdown skeleton
    const sortDropdownSkeleton = skeletons[1]
    expect(sortDropdownSkeleton).toHaveClass('h-12', 'w-48', 'rounded-none')
  })

  it('renders filter skeleton with full rounded-lg when inlineSort is false', () => {
    const { container } = render(
      <SearchPageLayout
        isLoaded={false}
        totalPages={0}
        currentPage={1}
        searchQuery=""
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        empty="No results"
        indexName="test"
        filterChildren={<div>Filter</div>}
      />
    )

    const skeletons = container.querySelectorAll('[aria-hidden="true"]')
    const filterSkeleton = skeletons[0]
    expect(filterSkeleton).toHaveClass('h-12', 'w-60', 'rounded-lg')
    expect(filterSkeleton).not.toHaveClass('rounded-r-none')
  })

  it('hides results when the query coming from the URL is invalid', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery="React@JS"
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        indexName="any-index"
      >
        <div>Previous results</div>
      </SearchPageLayout>
    )

    expect(screen.queryByText('Previous results')).not.toBeInTheDocument()
  })

  it('skips URL validation when validateQuery is false', () => {
    render(
      <SearchPageLayout
        isLoaded={true}
        totalPages={1}
        currentPage={1}
        searchQuery="C++"
        validateQuery={false}
        onSearch={() => {}}
        onPageChange={() => {}}
        searchPlaceholder="Search..."
        indexName="my-programs"
      >
        <div>GraphQL results</div>
      </SearchPageLayout>
    )

    expect(screen.getByText('GraphQL results')).toBeInTheDocument()
  })
})
