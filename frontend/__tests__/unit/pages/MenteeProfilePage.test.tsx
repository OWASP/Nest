import { useQuery } from '@apollo/client/react'
import { render, screen, fireEvent, within } from '@testing-library/react'
import { useParams } from 'next/navigation'
import React from 'react'
import { handleAppError } from 'app/global-error'
import MenteeProfilePage from 'app/my/mentorship/programs/[programKey]/modules/[moduleKey]/mentees/[menteeKey]/page'
import { getDeadlineCategory } from 'utils/deadlineUtils'

// Mock dependencies
jest.mock('@apollo/client/react', () => ({
  ...jest.requireActual('@apollo/client/react'),
  useQuery: jest.fn(),
}))

jest.mock('next/navigation', () => ({
  useParams: jest.fn(),
  useRouter: () => ({
    push: jest.fn(),
  }),
}))

jest.mock('app/global-error', () => ({
  handleAppError: jest.fn(),
  ErrorDisplay: ({ title }: { title: string }) => <div>{title}</div>,
}))

// Mock components
jest.mock('components/LabelList', () => ({
  LabelList: ({ labels, entityKey: _entityKey }: { labels: string[]; entityKey: string }) => (
    <div data-testid="label-list">{labels.join(', ')}</div>
  ),
}))

jest.mock('next/image', () => ({
  __esModule: true,
  default: (props: Record<string, unknown>) => {
    // eslint-disable-next-line @next/next/no-img-element
    return <img {...props} alt={(props.alt as string) || ''} />
  },
}))

jest.mock('@heroui/tooltip', () => ({
  Tooltip: ({
    children,
    content,
    isDisabled,
  }: {
    children: React.ReactNode
    content: string
    isDisabled?: boolean
  }) => {
    if (isDisabled) {
      return <>{children}</>
    }
    return (
      <div data-testid="tooltip" data-content={content}>
        {children}
      </div>
    )
  },
}))

jest.mock('@heroui/select', () => {
  return {
    Select: ({
      children,
      selectedKeys,
      onSelectionChange,
      'aria-label': ariaLabel,
      classNames: _classNames,
      size: _size,
      ...props
    }: {
      children: React.ReactNode
      selectedKeys: Set<string>
      onSelectionChange?: (keys: Set<string>) => void
      'aria-label'?: string
      classNames?: Record<string, string>
      size?: string
    }) => {
      const [isOpen, setIsOpen] = React.useState(false)
      const selectedKey = Array.from(selectedKeys)[0] || 'all'

      const handleItemClick = (key: string) => {
        if (onSelectionChange) {
          onSelectionChange(new Set([key]))
        }
        setIsOpen(false)
      }

      return (
        <div data-testid="select-wrapper" {...props}>
          <button
            type="button"
            aria-label={ariaLabel}
            aria-expanded={isOpen}
            aria-controls="select-popover"
            onClick={() => setIsOpen(!isOpen)}
            data-testid="select-trigger"
          >
            {selectedKey}
          </button>
          <button
            type="button"
            data-testid="select-trigger-empty"
            onClick={() => onSelectionChange?.(new Set())}
            style={{ display: 'none' }}
          >
            Trigger Empty Selection
          </button>
          {isOpen && (
            <div id="select-popover" data-testid="select-popover" aria-label="Options">
              {React.Children.map(children, (child: React.ReactElement) => {
                const itemKey = String(child.key ?? '')
                return React.cloneElement(child, {
                  'data-key': itemKey,
                  onClick: () => handleItemClick(itemKey),
                } as Partial<unknown>)
              })}
            </div>
          )}
        </div>
      )
    },
    SelectItem: ({
      children,
      onClick,
      'data-key': dataKey,
      classNames: _classNames,
      ...props
    }: {
      children: React.ReactNode
      onClick?: () => void
      'data-key'?: string
      classNames?: Record<string, string>
    }) => (
      <button
        type="button"
        data-testid="select-item"
        data-key={dataKey}
        onClick={onClick}
        {...props}
      >
        {children}
      </button>
    ),
  }
})

const mockUseQuery = useQuery as unknown as jest.Mock
const mockUseParams = useParams as jest.Mock
const mockHandleAppError = handleAppError as jest.Mock

const mockMenteeData = {
  getMenteeDetails: {
    id: 'mentee1',
    login: 'test-mentee',
    name: 'Test Mentee',
    avatarUrl: 'http://example.com/avatar.png',
    bio: 'A test bio.',
    domains: ['frontend', 'backend'],
    tags: ['react', 'nodejs'],
  },
  assignments: [
    {
      id: 'issue1',
      number: 101,
      title: 'Open Issue 1',
      state: 'open',
      url: 'http://example.com/issue1',
      labels: ['bug'],
    },
    {
      id: 'issue2',
      number: 102,
      title: 'Closed Issue 1',
      state: 'closed',
      url: 'http://example.com/issue2',
      labels: ['feature'],
    },
    {
      id: 'issue3',
      number: 103,
      title: 'Open Issue 2',
      state: 'open',
      url: 'http://example.com/issue3',
      labels: ['docs'],
    },
  ],
}

type AssignmentFixture = {
  [key: string]: unknown
  state: string
  taskDeadline?: string | null
}

const DEADLINE_CATEGORY_BY_ENUM: Record<string, string> = {
  OVERDUE: 'overdue',
  DUE_SOON: 'due-soon',
  UPCOMING: 'upcoming',
  NO_DEADLINE: 'no-deadline',
}

const mockProfileQuery = (result: {
  data?: { assignments?: AssignmentFixture[]; getMenteeDetails?: unknown }
  loading: boolean
  error?: unknown
}) => {
  mockUseQuery.mockImplementation((_query, { variables }) => {
    if (!result.data) return result

    const { assignments = [], ...data } = result.data
    const { status, deadlineCategory, limit, offset } = variables
    const matching = assignments.filter(
      (issue) =>
        (!status || issue.state.toUpperCase() === status) &&
        (!deadlineCategory ||
          getDeadlineCategory(issue.taskDeadline) === DEADLINE_CATEGORY_BY_ENUM[deadlineCategory])
    )

    return {
      ...result,
      data: {
        ...data,
        getMenteeModuleIssuesPage: {
          items: matching.slice(offset, offset + limit).map(({ taskDeadline, ...issue }) => ({
            issue,
            taskDeadline: taskDeadline ?? null,
          })),
          openCount: assignments.filter((issue) => issue.state === 'open').length,
          closedCount: assignments.filter((issue) => issue.state === 'closed').length,
          matchingCount: matching.length,
        },
      },
    }
  })
}

describe('MenteeProfilePage', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      menteeKey: 'test-mentee',
    })
  })

  it('renders a loading spinner while data is being fetched', () => {
    mockProfileQuery({ data: undefined, loading: true, error: undefined })
    render(<MenteeProfilePage />)
    expect(screen.getAllByAltText('Loading indicator')[0]).toBeInTheDocument()
  })

  it('calls handleAppError on query error', () => {
    const error = new Error('Test error')
    mockProfileQuery({ data: undefined, loading: false, error })
    render(<MenteeProfilePage />)
    expect(mockHandleAppError).toHaveBeenCalledWith(error)
  })

  it('renders a 404 error if the mentee is not found', () => {
    mockProfileQuery({
      data: { getMenteeDetails: null },
      loading: false,
      error: undefined,
    })
    render(<MenteeProfilePage />)
    expect(screen.getByText('Mentee Not Found')).toBeInTheDocument()
  })

  it('renders the mentee profile and issues successfully', () => {
    mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    // Check header
    expect(screen.getByText('Test Mentee')).toBeInTheDocument()
    expect(screen.getByText('@test-mentee')).toBeInTheDocument()
    expect(screen.getByText('A test bio.')).toBeInTheDocument()

    // Check domains and skills
    const domainsHeading = screen.getByRole('heading', { name: /Domains/i })
    const domainsContainer = domainsHeading.parentElement
    if (!domainsContainer) {
      throw new Error('Domains container not found')
    }
    expect(within(domainsContainer).getByTestId('label-list')).toHaveTextContent(
      'frontend, backend'
    )

    const skillsHeading = screen.getByRole('heading', { name: /Skills & Technologies/i })
    const skillsContainer = skillsHeading.parentElement
    if (!skillsContainer) {
      throw new Error('Skills container not found')
    }
    expect(within(skillsContainer).getByTestId('label-list')).toHaveTextContent('react, nodejs')

    // Check issues (appear in both desktop and mobile views)
    const openIssue1Elements = screen.getAllByText('Open Issue 1')
    const closedIssue1Elements = screen.getAllByText('Closed Issue 1')
    const openIssue2Elements = screen.getAllByText('Open Issue 2')
    expect(openIssue1Elements.length).toBeGreaterThan(0)
    expect(closedIssue1Elements.length).toBeGreaterThan(0)
    expect(openIssue2Elements.length).toBeGreaterThan(0)
  })

  it('filters issues correctly when the dropdown is used', () => {
    mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    const statusFilterButton = screen.getByLabelText('Filter by status')

    // Filter for open issues
    fireEvent.click(statusFilterButton)
    const openOption = screen.getByText('Open (2)')
    fireEvent.click(openOption)
    const openIssue1Elements = screen.getAllByText('Open Issue 1')
    const openIssue2Elements = screen.getAllByText('Open Issue 2')
    expect(openIssue1Elements.length).toBeGreaterThan(0)
    expect(openIssue2Elements.length).toBeGreaterThan(0)
    expect(screen.queryByText('Closed Issue 1')).not.toBeInTheDocument()

    // Filter for closed issues
    fireEvent.click(statusFilterButton)
    const closedOption = screen.getByText('Closed (1)')
    fireEvent.click(closedOption)
    const closedIssue1Elements = screen.getAllByText('Closed Issue 1')
    expect(closedIssue1Elements.length).toBeGreaterThan(0)
    expect(screen.queryByText('Open Issue 1')).not.toBeInTheDocument()
    expect(screen.queryByText('Open Issue 2')).not.toBeInTheDocument()
  })

  it('requests the older overdue assignment and shows full counts across server pages', () => {
    const closed = mockMenteeData.assignments[1]
    const assignments = Array.from({ length: 50 }, (_, index) => ({
      ...closed,
      id: `closed-${index}`,
      number: 100 + index,
      title: `Closed assignment ${index}`,
      taskDeadline: null as string | null,
    }))
    assignments.push({
      ...mockMenteeData.assignments[0],
      title: 'Older overdue assignment',
      taskDeadline: '2000-01-01T00:00:00Z',
    })
    mockProfileQuery({ data: { ...mockMenteeData, assignments }, loading: false })
    render(<MenteeProfilePage />)

    expect(screen.queryByText('Older overdue assignment')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Go to next page' }))
    expect(mockUseQuery.mock.lastCall?.[1].variables).toMatchObject({ limit: 20, offset: 20 })

    fireEvent.click(screen.getByLabelText('Filter by status'))
    expect(screen.getByText('Closed (50)')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Open (1)'))
    expect(mockUseQuery.mock.lastCall?.[1].variables).toMatchObject({
      offset: 0,
      status: 'OPEN',
    })
    fireEvent.click(screen.getByLabelText('Filter by deadline'))
    fireEvent.click(within(screen.getByTestId('select-popover')).getByText('Overdue'))
    expect(mockUseQuery.mock.lastCall?.[1].variables).toMatchObject({
      offset: 0,
      status: 'OPEN',
      deadlineCategory: 'OVERDUE',
    })
    expect(screen.getAllByText('Older overdue assignment').length).toBeGreaterThan(0)
    expect(screen.queryByText('No issues found for the selected filter.')).not.toBeInTheDocument()
  })

  it('keeps the profile and allows retrying when a filter request fails', () => {
    const refetch = jest.fn().mockResolvedValue({})
    const previousData = {
      getMenteeDetails: mockMenteeData.getMenteeDetails,
      getMenteeModuleIssuesPage: { items: [], matchingCount: 3, openCount: 2, closedCount: 1 },
    }
    const error = new Error('Filter request failed')
    mockUseQuery.mockImplementation((_query, { variables }) =>
      variables.status
        ? { error, previousData, loading: false, refetch }
        : { data: previousData, loading: false }
    )
    render(<MenteeProfilePage />)
    fireEvent.click(screen.getByLabelText('Filter by status'))
    fireEvent.click(screen.getByText('Open (2)'))

    expect(screen.getByText('Test Mentee')).toBeInTheDocument()
    expect(screen.getByLabelText('Filter by deadline')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Could not load assigned issues.')
    expect(screen.queryByText('Error loading mentee')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(refetch).toHaveBeenCalledTimes(1)
  })

  it('returns to the last valid page after the assignment count shrinks', () => {
    const issue = mockMenteeData.assignments[0]
    let matchingCount = 21
    const getData = (offset: number) => ({
      getMenteeDetails: mockMenteeData.getMenteeDetails,
      getMenteeModuleIssuesPage: {
        items: offset < matchingCount ? [{ issue, taskDeadline: null }] : [],
        matchingCount,
        openCount: matchingCount,
        closedCount: 0,
      },
    })
    let secondPageLoading = true
    mockUseQuery.mockImplementation((_query, { variables: { offset } }) =>
      offset === 20 && secondPageLoading
        ? { previousData: getData(0), loading: true }
        : { data: getData(offset), loading: false }
    )
    const { rerender } = render(<MenteeProfilePage />)
    fireEvent.click(screen.getByRole('button', { name: 'Go to next page' }))
    expect(mockUseQuery.mock.lastCall?.[1].variables.offset).toBe(20)
    expect(screen.getAllByText('Loading issues...').length).toBeGreaterThan(0)

    matchingCount = 20
    secondPageLoading = false
    rerender(<MenteeProfilePage />)
    expect(mockUseQuery.mock.lastCall?.[1].variables.offset).toBe(0)
    expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
  })

  it('shows a message when no issues are assigned', () => {
    const noIssuesData = {
      ...mockMenteeData,
      assignments: [],
    }
    mockProfileQuery({ data: noIssuesData, loading: false, error: undefined })
    render(<MenteeProfilePage />)
    const emptyMessages = screen.getAllByText('No issues found for the selected filter.')
    expect(emptyMessages.length).toBeGreaterThan(0)
  })

  describe('handleIssueClick', () => {
    beforeEach(() => {
      jest.spyOn(globalThis, 'open').mockImplementation(() => null)
    })

    afterEach(() => {
      jest.restoreAllMocks()
    })

    it('opens the issue URL in a new tab when clicking on an issue with a URL', () => {
      mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      // The IssuesTable component renders the title as a button - click on it
      const issueButton = screen.getAllByRole('button', { name: 'Open Issue 1' })[0]
      fireEvent.click(issueButton)
      expect(window.open).toHaveBeenCalledWith(
        'http://example.com/issue1',
        '_blank',
        'noopener,noreferrer'
      )
    })

    it('opens the selected repository issue when GitHub numbers overlap', () => {
      const issue = mockMenteeData.assignments[0]
      mockProfileQuery({
        data: {
          ...mockMenteeData,
          assignments: [
            { ...issue, id: 'repo-a', title: 'Repo A', url: 'https://github.com/org/a/issues/101' },
            { ...issue, id: 'repo-b', title: 'Repo B', url: 'https://github.com/org/b/issues/101' },
          ],
        },
        loading: false,
      })
      render(<MenteeProfilePage />)
      fireEvent.click(screen.getByRole('button', { name: 'Repo B' }))
      expect(window.open).toHaveBeenCalledWith(
        'https://github.com/org/b/issues/101',
        '_blank',
        'noopener,noreferrer'
      )
    })

    it('does not call window.open when issue has no URL', () => {
      const dataWithNoUrl = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Issue without URL',
            state: 'open',
            url: '',
            labels: ['bug'],
          },
        ],
      }
      mockProfileQuery({ data: dataWithNoUrl, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      const issueButton = screen.getAllByRole('button', { name: 'Issue without URL' })[0]
      fireEvent.click(issueButton)
      // window.open should not be called for empty URL
      expect(window.open).not.toHaveBeenCalled()
    })

    it('does not call window.open when issue URL is undefined', () => {
      const dataWithUndefinedUrl = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Issue with undefined URL',
            state: 'open',
            url: undefined,
            labels: ['bug'],
          },
        ],
      }
      mockProfileQuery({ data: dataWithUndefinedUrl, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      const issueButton = screen.getAllByRole('button', { name: 'Issue with undefined URL' })[0]
      fireEvent.click(issueButton)
      // window.open should not be called for undefined URL
      expect(window.open).not.toHaveBeenCalled()
    })
  })

  it('renders mentee name from login when name is not provided', () => {
    const dataWithoutName = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        name: null,
      },
    }
    mockProfileQuery({ data: dataWithoutName, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    // Should show login as the heading when name is null
    const headings = screen.getAllByRole('heading')
    const nameHeading = headings.find((h) => h.textContent === 'test-mentee')
    expect(nameHeading).toBeInTheDocument()
  })

  it('does not render bio section when bio is not provided', () => {
    const dataWithoutBio = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        bio: null,
      },
    }
    mockProfileQuery({ data: dataWithoutBio, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.queryByText('A test bio.')).not.toBeInTheDocument()
  })

  it('does not render domains/skills section when both are empty', () => {
    const dataWithoutDomainsAndTags = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: [],
        tags: [],
      },
    }
    mockProfileQuery({
      data: dataWithoutDomainsAndTags,
      loading: false,
      error: undefined,
    })
    render(<MenteeProfilePage />)

    expect(screen.queryByRole('heading', { name: /Domains/i })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: /Skills & Technologies/i })
    ).not.toBeInTheDocument()
  })

  it('renders only domains section when tags are empty', () => {
    const dataWithOnlyDomains = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: ['frontend'],
        tags: [],
      },
    }
    mockProfileQuery({ data: dataWithOnlyDomains, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.getByRole('heading', { name: /Domains/i })).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: /Skills & Technologies/i })
    ).not.toBeInTheDocument()
  })

  it('renders only skills section when domains are empty', () => {
    const dataWithOnlyTags = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: [],
        tags: ['react'],
      },
    }
    mockProfileQuery({ data: dataWithOnlyTags, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.queryByRole('heading', { name: /Domains/i })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Skills & Technologies/i })).toBeInTheDocument()
  })

  it('handles issues with null labels using fallback', () => {
    const dataWithNullLabels = {
      ...mockMenteeData,
      assignments: [
        {
          id: 'issue1',
          number: 101,
          title: 'Issue with null labels',
          state: 'open',
          url: 'http://example.com/issue1',
          labels: null,
        },
      ],
    }
    mockProfileQuery({ data: dataWithNullLabels, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.getAllByText('Issue with null labels').length).toBeGreaterThan(0)
  })

  it('handles issues with undefined labels using fallback', () => {
    const dataWithUndefinedLabels = {
      ...mockMenteeData,
      assignments: [
        {
          id: 'issue1',
          number: 101,
          title: 'Issue with undefined labels',
          state: 'open',
          url: 'http://example.com/issue1',
          labels: undefined,
        },
      ],
    }
    mockProfileQuery({
      data: dataWithUndefinedLabels,
      loading: false,
      error: undefined,
    })
    render(<MenteeProfilePage />)

    expect(screen.getAllByText('Issue with undefined labels').length).toBeGreaterThan(0)
  })

  it('handles null domains with nullish coalescing', () => {
    const dataWithNullDomains = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: null,
        tags: ['react'],
      },
    }
    mockProfileQuery({ data: dataWithNullDomains, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.queryByRole('heading', { name: /Domains/i })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Skills & Technologies/i })).toBeInTheDocument()
  })

  it('handles null tags with nullish coalescing', () => {
    const dataWithNullTags = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: ['frontend'],
        tags: null,
      },
    }
    mockProfileQuery({ data: dataWithNullTags, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.getByRole('heading', { name: /Domains/i })).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: /Skills & Technologies/i })
    ).not.toBeInTheDocument()
  })

  it('does not change filter when selection is empty', () => {
    mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)

    const emptyTriggers = screen.getAllByTestId('select-trigger-empty')
    fireEvent.click(emptyTriggers[0])

    expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)
  })

  it('uses fallback for invalid status filter', () => {
    mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)

    const statusFilterButton = screen.getByLabelText('Filter by status')
    fireEvent.click(statusFilterButton)

    const openOption = screen.getByText('Open (2)')
    fireEvent.click(openOption)

    expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Open Issue 2').length).toBeGreaterThan(0)
    expect(screen.queryByText('Closed Issue 1')).not.toBeInTheDocument()
  })

  it('handles undefined domains and tags', () => {
    const dataWithUndefined = {
      ...mockMenteeData,
      getMenteeDetails: {
        ...mockMenteeData.getMenteeDetails,
        domains: undefined,
        tags: undefined,
      },
    }
    mockProfileQuery({ data: dataWithUndefined, loading: false, error: undefined })
    render(<MenteeProfilePage />)

    expect(screen.queryByRole('heading', { name: /Domains/i })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: /Skills & Technologies/i })
    ).not.toBeInTheDocument()
  })

  describe('deadline filtering', () => {
    const selectDeadlineOption = (labelText: string) => {
      const deadlineFilterButton = screen.getByLabelText('Filter by deadline')
      fireEvent.click(deadlineFilterButton)
      const options = screen.getAllByText(labelText)
      const selectItem = options.find((el) => el.dataset.testid === 'select-item')
      if (selectItem) fireEvent.click(selectItem)
    }

    it('filters issues by overdue deadline category', () => {
      const now = new Date()
      const overdueDate = new Date(now.getTime() - 10 * 24 * 60 * 60 * 1000).toISOString() // 10 days ago

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Overdue Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: overdueDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Upcoming Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString(), // 30 days from now
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('Overdue')
      expect(screen.getAllByText('Overdue Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Upcoming Issue')).not.toBeInTheDocument()
    })

    it('filters issues by due-soon deadline category', () => {
      const now = new Date()
      const dueSoonDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString() // 3 days from now

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Due Soon Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Upcoming Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString(), // 30 days from now
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('Due Soon')
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Upcoming Issue')).not.toBeInTheDocument()
    })

    it('filters issues by upcoming deadline category', () => {
      const now = new Date()
      const upcomingDate = new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString() // 30 days from now

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Upcoming Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: upcomingDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Due Soon Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString(), // 3 days from now
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('Upcoming')
      expect(screen.getAllByText('Upcoming Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Due Soon Issue')).not.toBeInTheDocument()
    })

    it('filters issues by no-deadline category', () => {
      const now = new Date()
      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'No Deadline Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: null,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'With Deadline Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString(), // 30 days from now
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('No Deadline')
      expect(screen.getAllByText('No Deadline Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('With Deadline Issue')).not.toBeInTheDocument()
    })

    it('resets pagination when deadline filter is changed', () => {
      const now = new Date()
      const dueSoonDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString()

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Due Soon Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Another Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString(),
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('Due Soon')
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Another Issue')).not.toBeInTheDocument()
    })

    it('shows all issues when deadline filter is set to "All"', () => {
      const now = new Date()
      const dueSoonDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString()
      const upcomingDate = new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString()

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Due Soon Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Upcoming Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: upcomingDate,
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('Due Soon')
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Upcoming Issue')).not.toBeInTheDocument()

      selectDeadlineOption('All')
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Upcoming Issue').length).toBeGreaterThan(0)
    })

    it('handles issues with undefined deadline', () => {
      const now = new Date()
      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Issue with undefined deadline',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: undefined,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'With Deadline',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString(),
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      selectDeadlineOption('No Deadline')
      expect(screen.getAllByText('Issue with undefined deadline').length).toBeGreaterThan(0)
      expect(screen.queryByText('With Deadline')).not.toBeInTheDocument()
    })
  })

  describe('combined deadline and status filtering', () => {
    it('applies both deadline and status filters together', () => {
      const now = new Date()
      const dueSoonDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString()
      const upcomingDate = new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString()

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Open Due Soon',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Closed Due Soon',
            state: 'closed',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue3',
            number: 103,
            title: 'Open Upcoming',
            state: 'open',
            url: 'http://example.com/issue3',
            labels: ['docs'],
            taskDeadline: upcomingDate,
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      const deadlineFilterButton = screen.getByLabelText('Filter by deadline')
      fireEvent.click(deadlineFilterButton)
      const dueSoonOptions = screen.getAllByText('Due Soon')
      const dueSoonSelectItem = dueSoonOptions.find((el) => el.dataset.testid === 'select-item')
      if (dueSoonSelectItem) fireEvent.click(dueSoonSelectItem)

      const statusFilterButton = screen.getByLabelText('Filter by status')
      fireEvent.click(statusFilterButton)
      const openSelectItems = screen.getAllByTestId('select-item')
      const openStatusOption = openSelectItems.find((el) => el.textContent?.includes('Open'))
      if (openStatusOption) fireEvent.click(openStatusOption)

      expect(screen.getAllByText('Open Due Soon').length).toBeGreaterThan(0)
      expect(screen.queryByText('Closed Due Soon')).not.toBeInTheDocument()
      expect(screen.queryByText('Open Upcoming')).not.toBeInTheDocument()
    })

    it('does not filter by deadline when DEADLINE_ALL is selected', () => {
      const now = new Date()
      const overdueDate = new Date(now.getTime() - 5 * 24 * 60 * 60 * 1000).toISOString()
      const dueSoonDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000).toISOString()
      const upcomingDate = new Date(now.getTime() + 30 * 24 * 60 * 60 * 1000).toISOString()

      const dataWithDeadlines = {
        ...mockMenteeData,
        assignments: [
          {
            id: 'issue1',
            number: 101,
            title: 'Overdue Issue',
            state: 'open',
            url: 'http://example.com/issue1',
            labels: ['bug'],
            taskDeadline: overdueDate,
          },
          {
            id: 'issue2',
            number: 102,
            title: 'Due Soon Issue',
            state: 'open',
            url: 'http://example.com/issue2',
            labels: ['feature'],
            taskDeadline: dueSoonDate,
          },
          {
            id: 'issue3',
            number: 103,
            title: 'Upcoming Issue',
            state: 'open',
            url: 'http://example.com/issue3',
            labels: ['docs'],
            taskDeadline: upcomingDate,
          },
        ],
      }
      mockProfileQuery({ data: dataWithDeadlines, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      expect(screen.getAllByText('Overdue Issue').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Upcoming Issue').length).toBeGreaterThan(0)

      const deadlineFilterButton = screen.getByLabelText('Filter by deadline')
      fireEvent.click(deadlineFilterButton)
      const upcomingOptions = screen.getAllByText('Upcoming')
      const upcomingSelectItem = upcomingOptions.find((el) => el.dataset.testid === 'select-item')
      if (upcomingSelectItem) fireEvent.click(upcomingSelectItem)

      expect(screen.getAllByText('Upcoming Issue').length).toBeGreaterThan(0)
      expect(screen.queryByText('Overdue Issue')).not.toBeInTheDocument()
      expect(screen.queryByText('Due Soon Issue')).not.toBeInTheDocument()

      fireEvent.click(deadlineFilterButton)
      const allOptions = screen.getAllByText('All')
      const allSelectItem = allOptions.find((el) => el.dataset.testid === 'select-item')
      if (allSelectItem) fireEvent.click(allSelectItem)

      expect(screen.getAllByText('Overdue Issue').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Due Soon Issue').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Upcoming Issue').length).toBeGreaterThan(0)
    })

    it('does not change status filter when selection is empty', () => {
      mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)

      const emptyTriggers = screen.getAllByTestId('select-trigger-empty')
      if (emptyTriggers[1]) {
        fireEvent.click(emptyTriggers[1])
      }

      expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Open Issue 2').length).toBeGreaterThan(0)
    })

    it('resets pagination when status filter is changed', () => {
      mockProfileQuery({ data: mockMenteeData, loading: false, error: undefined })
      render(<MenteeProfilePage />)

      expect(screen.getAllByText('Open Issue 1').length).toBeGreaterThan(0)
      expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)

      const statusFilterButton = screen.getByLabelText('Filter by status')
      fireEvent.click(statusFilterButton)
      const closedOption = screen.getByText('Closed (1)')
      fireEvent.click(closedOption)

      expect(screen.getAllByText('Closed Issue 1').length).toBeGreaterThan(0)
      expect(screen.queryByText('Open Issue 1')).not.toBeInTheDocument()
      expect(screen.queryByText('Open Issue 2')).not.toBeInTheDocument()
    })
  })
})
