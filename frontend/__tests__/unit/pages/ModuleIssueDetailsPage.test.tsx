import { useQuery } from '@apollo/client/react'
import { render, screen, fireEvent, waitFor, within, act } from '@testing-library/react'
import { useIssueMutations } from 'hooks/useIssueMutations'
import { useParams } from 'next/navigation'
import { useSession } from 'next-auth/react'
import ModuleIssueDetailsPage from 'app/my/mentorship/programs/[programKey]/modules/[moduleKey]/issues/[issueId]/page'
import { GetManagementModuleIssueViewDocument } from 'types/__generated__/issueQueries.generated'
import { GetManagementProgramAdminsAndModulesDocument } from 'types/__generated__/moduleQueries.generated'

// Mock dependencies
jest.mock('@apollo/client/react', () => ({
  ...jest.requireActual('@apollo/client/react'),
  useQuery: jest.fn(),
}))

jest.mock('next/navigation', () => ({
  useParams: jest.fn(),
  useRouter: jest.fn(() => ({
    push: jest.fn(),
    replace: jest.fn(),
  })),
}))

jest.mock('components/MarkdownWrapper', () => {
  return jest.fn(({ content }: { content: string }) => (
    <div data-testid="markdown-content">{content}</div>
  ))
})

jest.mock('hooks/useIssueMutations')

jest.mock('next-auth/react', () => ({
  useSession: jest.fn(() => ({
    data: {
      user: {
        login: 'test-user',
        email: 'test@example.com',
        name: 'Test User',
      },
    },
    status: 'authenticated',
  })),
}))

const mockUseQuery = useQuery as unknown as jest.Mock
const mockUseParams = useParams as jest.Mock
const mockUseIssueMutations = useIssueMutations as unknown as jest.Mock
const mockUseSession = useSession as jest.Mock

const mockAssignIssue = jest.fn()
const mockUnassignIssue = jest.fn()
const mockSetTaskDeadline = jest.fn()
const mockClearTaskDeadline = jest.fn()

const mockAccessData = {
  managementProgram: {
    admins: [{ login: 'test-user' }],
  },
  managementModule: {
    mentors: [{ login: 'test-user' }],
  },
}

const mockIssueData = {
  managementModule: {
    issueById: {
      id: '1',
      title: 'Test Issue Title',
      body: 'This is the issue body.',
      number: 123,
      state: 'open',
      isMerged: false,
      organizationName: 'org',
      repositoryName: 'repo',
      url: 'https://github.com/issue/123',
      assignees: [
        {
          id: 'assignee1',
          login: 'user1',
          name: 'User One',
          avatarUrl: 'https://example.com/avatar1.png',
        },
      ],
      labels: ['bug', 'critical'],
      pullRequests: [
        {
          id: 'pr1',
          title: 'Fix for test issue',
          url: 'https://github.com/pr/1',
          state: 'open',
          mergedAt: null,
          createdAt: new Date().toISOString(),
          author: {
            login: 'dev1',
            avatarUrl: 'https://example.com/dev-avatar1.png',
          },
        },
      ],
    },
    userRole: 'mentor',
    menteeCanManageDeadlines: false,
    startedAt: null,
    endedAt: null,
    taskAssignedAt: new Date().toISOString(),
    taskDeadline: null,
    interestedUsers: [
      {
        id: 'user2',
        login: 'user2',
        avatarUrl: 'https://example.com/avatar2.png',
      },
    ],
  },
}

// Builds the single role-aware query (managementModule) response for a mentee.
const menteeIssueView = (
  issueOverrides: Record<string, unknown> = {},
  moduleOverrides: Record<string, unknown> = {}
) => ({
  managementModule: {
    userRole: 'mentee',
    menteeCanManageDeadlines: false,
    startedAt: null,
    endedAt: null,
    taskDeadline: null,
    taskAssignedAt: null,
    interestedUsers: [],
    issueMentees: [],
    ...moduleOverrides,
    issueById: {
      id: '1',
      number: 42,
      title: 'Mentee Issue',
      body: '',
      url: 'https://github.com/issue/42',
      state: 'open',
      isMerged: false,
      organizationName: 'OWASP',
      repositoryName: 'Nest',
      labels: [],
      assignees: [
        {
          id: '1',
          login: 'mentee1',
          name: 'Mentee',
          avatarUrl: 'https://github.com/mentee1.png',
        },
      ],
      pullRequests: [],
      ...issueOverrides,
    },
  },
})

// A GraphQL error carrying the FORBIDDEN extension, as the backend returns for
// a user with no role on the module.
const forbiddenError = {
  graphQLErrors: [{ message: 'Forbidden', extensions: { code: 'FORBIDDEN' } }],
}

function setupQueryMock(issueData: unknown = mockIssueData, accessData: unknown = mockAccessData) {
  mockUseQuery.mockImplementation((query) => {
    if (query === GetManagementProgramAdminsAndModulesDocument) {
      return { data: accessData, loading: false, error: undefined }
    }
    if (query === GetManagementModuleIssueViewDocument) {
      return { data: issueData, loading: false, error: undefined }
    }
    return { data: undefined, loading: false, error: undefined }
  })
}

function setupQueryMockLoading() {
  mockUseQuery.mockImplementation((query) => {
    if (query === GetManagementProgramAdminsAndModulesDocument) {
      return { data: mockAccessData, loading: false, error: undefined }
    }
    if (query === GetManagementModuleIssueViewDocument) {
      return { data: undefined, loading: true, error: undefined }
    }
    return { data: undefined, loading: true, error: undefined }
  })
}

function setupQueryMockError(error: Error) {
  mockUseQuery.mockImplementation((query) => {
    if (query === GetManagementProgramAdminsAndModulesDocument) {
      return { data: mockAccessData, loading: false, error: undefined }
    }
    if (query === GetManagementModuleIssueViewDocument) {
      return { data: undefined, loading: false, error }
    }
    return { data: undefined, loading: false, error: undefined }
  })
}

describe('ModuleIssueDetailsPage', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId: 'SXNzdWVOb2RlOjEyMw%3D%3D',
    })
    mockUseIssueMutations.mockReturnValue({
      assignIssue: mockAssignIssue,
      unassignIssue: mockUnassignIssue,
      setTaskDeadlineMutation: mockSetTaskDeadline,
      clearTaskDeadlineMutation: mockClearTaskDeadline,
      assigning: false,
      unassigning: false,
      settingDeadline: false,
      clearingDeadline: false,
      isEditingDeadline: false,
      setIsEditingDeadline: jest.fn(),
      deadlineInput: '',
      setDeadlineInput: jest.fn(),
    })

    setupQueryMock()
  })

  it.each([
    ['SXNzdWVOb2RlOjEyMw%3D%3D', 'SXNzdWVOb2RlOjEyMw=='],
    ['SXNzdWVOb2RlOjE%3D', 'SXNzdWVOb2RlOjE='],
    ['SXNzdWVOb2RlOjEy', 'SXNzdWVOb2RlOjEy'],
    ['SXNzdWVOb2RlOjEyMw==', 'SXNzdWVOb2RlOjEyMw=='],
  ])('passes the decoded route ID %s to the query and mutation hook', (routeId, issueId) => {
    mockUseParams.mockReturnValue({ programKey: 'prog1', moduleKey: 'mod1', issueId: routeId })

    render(<ModuleIssueDetailsPage />)

    expect(mockUseQuery).toHaveBeenCalledWith(
      GetManagementModuleIssueViewDocument,
      expect.objectContaining({
        variables: { programKey: 'prog1', moduleKey: 'mod1', issueId, limit: 4, offset: 0 },
        skip: false,
      })
    )
    expect(mockUseIssueMutations).toHaveBeenCalledWith({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId,
    })
  })

  it.each([undefined, '%', '%GG', '%E0%A4%A'])(
    'skips an invalid encoded route ID %s',
    (issueId) => {
      mockUseParams.mockReturnValue({ programKey: 'prog1', moduleKey: 'mod1', issueId })
      setupQueryMock(null)

      render(<ModuleIssueDetailsPage />)

      expect(mockUseQuery).toHaveBeenCalledWith(
        GetManagementModuleIssueViewDocument,
        expect.objectContaining({ skip: true })
      )
      expect(mockUseIssueMutations).toHaveBeenCalledWith({
        programKey: 'prog1',
        moduleKey: 'mod1',
        issueId: '',
      })
      expect(screen.getByText('Issue Not Found')).toBeInTheDocument()
    }
  )

  it('renders a loading spinner while data is being fetched', () => {
    setupQueryMockLoading()
    render(<ModuleIssueDetailsPage />)
    expect(screen.getAllByAltText('Loading indicator')[0]).toBeInTheDocument()
  })

  it('does not show full-page spinner when loading with cached issue (e.g. fetchMore)', () => {
    mockUseQuery.mockImplementation((query) => {
      if (query === GetManagementProgramAdminsAndModulesDocument) {
        return { data: mockAccessData, loading: false, error: undefined }
      }
      if (query === GetManagementModuleIssueViewDocument) {
        return {
          data: mockIssueData,
          loading: true,
          error: undefined,
          fetchMore: jest.fn(),
        }
      }
      return { data: undefined, loading: false, error: undefined }
    })
    render(<ModuleIssueDetailsPage />)
    expect(screen.queryByAltText('Loading indicator')).not.toBeInTheDocument()
    expect(screen.getByText('Test Issue Title')).toBeInTheDocument()
  })

  it('renders an error display on query error', () => {
    const error = new Error('Test error')
    setupQueryMockError(error)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('Error Loading Issue')).toBeInTheDocument()
    expect(screen.getByText(error.message)).toBeInTheDocument()
  })

  it('renders a 404 error if the issue is not found', () => {
    setupQueryMock({
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: null,
      },
    })
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('Issue Not Found')).toBeInTheDocument()
  })

  it('renders the issue details successfully', () => {
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('Test Issue Title')).toBeInTheDocument()
    expect(screen.getByText('This is the issue body.')).toBeInTheDocument()
    expect(screen.getByText('org/repo • #123')).toBeInTheDocument()
    expect(screen.getAllByText('Open')[0]).toBeInTheDocument()
    expect(screen.getByText('bug')).toBeInTheDocument()
    expect(screen.getByText('user1')).toBeInTheDocument()
    expect(screen.getByText('Fix for test issue')).toBeInTheDocument()
    expect(screen.getByText('@user2')).toBeInTheDocument()
  })

  it('calls assignIssue when assigning an interested user', async () => {
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)
    const interestedUsersHeading = screen.getByRole('heading', { name: /Interested Users/i })
    const userGrid = interestedUsersHeading.nextElementSibling
    expect(userGrid).not.toBeNull()
    const assignButton = within(userGrid as HTMLElement).getByRole('button', { name: /Assign/i })
    fireEvent.click(assignButton)

    await waitFor(() => {
      expect(mockAssignIssue).toHaveBeenCalledWith({
        variables: {
          programKey: 'prog1',
          moduleKey: 'mod1',
          issueId: 'SXNzdWVOb2RlOjEyMw==',
          userLogin: 'user2',
        },
      })
    })
  })

  it('calls unassignIssue when unassigning a user', async () => {
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)
    const unassignButton = screen.getByRole('button', { name: /Unassign @user1/i })
    fireEvent.click(unassignButton)

    await waitFor(() => {
      expect(mockUnassignIssue).toHaveBeenCalledWith({
        variables: {
          programKey: 'prog1',
          moduleKey: 'mod1',
          issueId: 'SXNzdWVOb2RlOjEyMw==',
          userLogin: 'user1',
        },
      })
    })
  })

  it('shows "No linked pull requests" when there are none', () => {
    const noPrData = {
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          pullRequests: [],
        },
      },
    }
    setupQueryMock(noPrData)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('No linked pull requests.')).toBeInTheDocument()
  })

  it('shows "No interested users yet" when there are none', () => {
    const noInterestedData = {
      managementModule: {
        ...mockIssueData.managementModule,
        interestedUsers: [],
      },
    }
    setupQueryMock(noInterestedData)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('No interested users yet.')).toBeInTheDocument()
  })

  describe('Task Timeline and Deadline', () => {
    it.each([
      { dayOffset: -1, expectedText: /\(overdue\)/, expectedColor: 'text-[#DA3633]' },
      { dayOffset: 2, expectedText: /\(2 days left\)/, expectedColor: 'text-[#F59E0B]' },
      {
        dayOffset: 10,
        expectedText: /\(10 days left\)/,
        expectedColor: 'text-gray-600 dark:text-gray-300',
      },
      {
        dayOffset: null,
        expectedText: /No deadline set/,
        expectedColor: 'text-gray-600 dark:text-gray-300',
      },
    ])(
      'renders deadline text for deadline with offset $dayOffset',
      ({ dayOffset, expectedText, expectedColor }) => {
        const today = new Date()
        let deadline = null
        if (dayOffset !== null) {
          const deadlineDate = new Date(today)
          deadlineDate.setDate(today.getDate() + dayOffset)
          deadline = deadlineDate.toISOString()
        }

        const dataWithDeadline = {
          ...mockIssueData,
          managementModule: { ...mockIssueData.managementModule, taskDeadline: deadline },
        }
        setupQueryMock(dataWithDeadline)
        render(<ModuleIssueDetailsPage />)
        const deadlineElement = screen.getByText(expectedText)
        expect(deadlineElement).toBeInTheDocument()
        expect(deadlineElement).toHaveClass(expectedColor)
      }
    )

    it('disables the deadline button when there are no assignees', () => {
      const noAssigneesData = {
        ...mockIssueData,
        managementModule: {
          ...mockIssueData.managementModule,
          issueById: {
            ...mockIssueData.managementModule.issueById,
            assignees: [],
          },
        },
      }
      setupQueryMock(noAssigneesData)
      render(<ModuleIssueDetailsPage />)
      const deadlineButton = screen.getByRole('button', { name: /No deadline set/i })
      expect(deadlineButton).toBeDisabled()
    })

    it('switches to an input field when the deadline is clicked', async () => {
      const setIsEditingDeadline = jest.fn()
      const baseMocks = (useIssueMutations as jest.Mock)()
      mockUseIssueMutations.mockReturnValue({
        ...baseMocks,
        setIsEditingDeadline,
      })
      setupQueryMock()
      render(<ModuleIssueDetailsPage />)
      const deadlineButton = screen.getByRole('button', { name: /No deadline set/i })
      fireEvent.click(deadlineButton)
      await waitFor(() => {
        expect(setIsEditingDeadline).toHaveBeenCalledWith(true)
      })
    })

    it('calls setTaskDeadlineMutation when a new date is selected', async () => {
      const setTaskDeadlineMutation = jest.fn()
      const baseMocks = (useIssueMutations as jest.Mock)()
      mockUseIssueMutations.mockReturnValue({
        ...baseMocks,
        isEditingDeadline: true, // Mock that we are in editing mode
        setTaskDeadlineMutation,
        deadlineInput: '', // Ensure input is controlled and can be found
      })
      setupQueryMock()
      render(<ModuleIssueDetailsPage />)

      const dateInput = screen.getByDisplayValue('')
      fireEvent.change(dateInput, { target: { value: '2025-12-25' } })

      await waitFor(() => {
        expect(setTaskDeadlineMutation).toHaveBeenCalled()
      })
    })
    it('populates input with existing deadline when clicked', async () => {
      const setDeadlineInput = jest.fn()
      const setIsEditingDeadline = jest.fn()
      const baseMocks = (useIssueMutations as jest.Mock)()

      mockUseIssueMutations.mockReturnValue({
        ...baseMocks,
        setDeadlineInput,
        setIsEditingDeadline,
      })

      const pastDate = new Date('2020-01-01').toISOString()
      const dataWithDeadline = {
        ...mockIssueData,
        managementModule: { ...mockIssueData.managementModule, taskDeadline: pastDate },
      }

      setupQueryMock(dataWithDeadline)
      render(<ModuleIssueDetailsPage />)

      const deadlineButton = screen.getByRole('button', { name: /\(overdue\)/i })
      fireEvent.click(deadlineButton)

      await waitFor(() => {
        expect(setDeadlineInput).toHaveBeenCalledWith('2020-01-01')
        expect(setIsEditingDeadline).toHaveBeenCalledWith(true)
      })
    })
  })

  describe('issue states', () => {
    it.each([
      { state: 'closed', isMerged: true, expectedText: 'Merged' },
      { state: 'closed', isMerged: false, expectedText: 'Closed' },
      { state: 'open', isMerged: false, expectedText: 'Open' },
    ])('renders issue state as "$expectedText"', ({ state, isMerged, expectedText }) => {
      const issueWithState = {
        ...mockIssueData,
        managementModule: {
          ...mockIssueData.managementModule,
          issueById: {
            ...mockIssueData.managementModule.issueById,
            state,
            isMerged,
          },
        },
      }
      setupQueryMock(issueWithState)
      render(<ModuleIssueDetailsPage />)
      expect(screen.getAllByText(expectedText)[0]).toBeInTheDocument()
    })
  })

  it('renders correctly with missing optional data', () => {
    const dataWithMissingFields = {
      managementModule: {
        ...mockIssueData.managementModule,
        taskAssignedAt: null,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          body: null,
          assignees: [{ id: 'a1', login: 'user1', name: null, avatarUrl: null }],
          pullRequests: [
            {
              id: 'pr1',
              title: 'PR',
              url: '',
              state: 'open',
              mergedAt: null,
              createdAt: new Date().toISOString(),
              author: null,
            },
          ],
        },
        interestedUsers: [{ id: 'u1', login: 'user2', avatarUrl: null }],
      },
    }
    setupQueryMock(dataWithMissingFields)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('No description.')).toBeInTheDocument()
    expect(screen.getByText('Not assigned')).toBeInTheDocument()
    expect(screen.getByText(/by Unknown/)).toBeInTheDocument()
    expect(screen.getByText('user1')).toBeInTheDocument()
    expect(screen.getByText('@user2')).toBeInTheDocument()
  })

  it('calls clearTaskDeadlineMutation when the date input is cleared', async () => {
    const clearTaskDeadlineMutation = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      isEditingDeadline: true, // Mock that we are in editing mode
      clearTaskDeadlineMutation,
      deadlineInput: '2025-12-25', // Mock an existing value
    })
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)

    const dateInput = screen.getByDisplayValue('2025-12-25')
    fireEvent.change(dateInput, { target: { value: '' } })

    await waitFor(() => {
      expect(clearTaskDeadlineMutation).toHaveBeenCalledWith({
        variables: {
          programKey: 'prog1',
          moduleKey: 'mod1',
          issueId: 'SXNzdWVOb2RlOjEyMw==',
        },
      })
    })
  })

  it('disables assign/unassign buttons when mutations are in progress', () => {
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      assigning: true,
      unassigning: true,
    })
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)

    const interestedUsersHeading = screen.getByRole('heading', { name: /Interested Users/i })
    const userGrid = interestedUsersHeading.nextElementSibling
    const assignButton = within(userGrid as HTMLElement).getByRole('button', { name: /Assign/i })
    expect(assignButton).toBeDisabled()

    const unassignButton = screen.getByRole('button', { name: /Unassign @user1/i })
    expect(unassignButton).toBeDisabled()
  })
  it('calls fetchMore when clicking Show More button', async () => {
    const fetchMoreMock = jest.fn().mockResolvedValue({
      data: {
        managementModule: {
          issueById: {
            pullRequests: [
              {
                id: 'pr-new',
                title: 'New PR',
                url: 'http://example.com',
                state: 'open',
                mergedAt: null,
                createdAt: new Date().toISOString(),
                author: { login: 'user-new', avatarUrl: '' },
              },
            ],
          },
        },
      },
    })

    mockUseQuery.mockImplementation((query) => {
      if (query === GetManagementProgramAdminsAndModulesDocument) {
        return { data: mockAccessData, loading: false, error: undefined }
      }
      if (query === GetManagementModuleIssueViewDocument) {
        return {
          data: {
            managementModule: {
              issueById: {
                ...mockIssueData.managementModule.issueById,
                pullRequests: Array.from({ length: 4 }, (_, i) => ({
                  ...mockIssueData.managementModule.issueById.pullRequests[0],
                  id: `pr-${i}`,
                })),
              },
            },
          },
          loading: false,
          error: undefined,
          fetchMore: fetchMoreMock,
        }
      }
      return { data: undefined, loading: false, error: undefined }
    })

    render(<ModuleIssueDetailsPage />)

    const showMoreButton = screen.getByRole('button', { name: /Show more/i })
    expect(showMoreButton).toBeInTheDocument()

    await act(async () => {
      fireEvent.click(showMoreButton)
    })

    expect(fetchMoreMock).toHaveBeenCalledWith(
      expect.objectContaining({
        variables: expect.objectContaining({
          offset: 4,
          limit: 4,
        }),
      })
    )
  })

  it('renders "(today)" for deadline that is exactly today', () => {
    const today = new Date()
    const todayDeadline = new Date(
      Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate())
    ).toISOString()

    const dataWithTodayDeadline = {
      ...mockIssueData,
      managementModule: { ...mockIssueData.managementModule, taskDeadline: todayDeadline },
    }
    setupQueryMock(dataWithTodayDeadline)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText(/\(today\)/)).toBeInTheDocument()
  })

  it('shows "Loading issue…" title when issueId is not available', () => {
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId: '',
    })
    setupQueryMock()
    render(<ModuleIssueDetailsPage />)

    const interestedUsersHeading = screen.getByRole('heading', { name: /Interested Users/i })
    const userGrid = interestedUsersHeading.nextElementSibling
    const assignButton = within(userGrid as HTMLElement).getByRole('button', { name: /Assign/i })
    expect(assignButton).toHaveAttribute('title', 'Loading issue…')
  })

  it('shows ShowMoreButton when there are more than 4 pull requests', async () => {
    const manyPRsData = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          pullRequests: Array.from({ length: 6 }, (_, i) => ({
            id: `pr${i + 1}`,
            title: `Pull Request ${i + 1}`,
            url: `https://github.com/pr/${i + 1}`,
            state: 'open',
            mergedAt: null,
            createdAt: new Date().toISOString(),
            author: {
              login: `dev${i + 1}`,
              avatarUrl: `https://example.com/avatar${i + 1}.png`,
            },
          })),
        },
      },
    }
    mockUseQuery.mockImplementation((query) => {
      if (query === GetManagementProgramAdminsAndModulesDocument) {
        return { data: mockAccessData, loading: false, error: undefined }
      }
      if (query === GetManagementModuleIssueViewDocument) {
        return {
          data: manyPRsData,
          loading: false,
          error: undefined,
          fetchMore: jest.fn().mockResolvedValue({ data: manyPRsData }),
        }
      }
      return { data: undefined, loading: false, error: undefined }
    })
    render(<ModuleIssueDetailsPage />)

    // Initially only 4 PRs should be visible
    expect(screen.getByText('Pull Request 1')).toBeInTheDocument()
    expect(screen.queryByText('Pull Request 5')).not.toBeInTheDocument()

    // Click ShowMoreButton to show all PRs
    const showMoreButton = screen.getByRole('button', { name: /show more/i })
    fireEvent.click(showMoreButton)

    await waitFor(() => {
      expect(screen.getByText('Pull Request 5')).toBeInTheDocument()
      expect(screen.getByText('Pull Request 6')).toBeInTheDocument()
    })
  })

  it('renders assignee name when login is not available', () => {
    const dataWithNameOnlyAssignee = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          assignees: [
            {
              id: 'assignee1',
              login: '',
              name: 'Fallback Name',
              avatarUrl: 'https://example.com/avatar1.png',
            },
          ],
        },
      },
    }
    setupQueryMock(dataWithNameOnlyAssignee)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('Fallback Name')).toBeInTheDocument()
  })

  it('renders placeholder avatar for assignee without avatarUrl', () => {
    const dataWithNoAvatarAssignee = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          assignees: [
            {
              id: 'assignee1',
              login: 'user1',
              name: 'User One',
              avatarUrl: null,
            },
          ],
        },
      },
    }
    setupQueryMock(dataWithNoAvatarAssignee)
    render(<ModuleIssueDetailsPage />)
    const placeholderDiv = document.querySelector('[aria-hidden="true"].rounded-full.bg-gray-400')
    expect(placeholderDiv).toBeInTheDocument()
  })

  it('handles null pullRequests array', () => {
    const dataWithNullPRs = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          pullRequests: null,
        },
      },
    }
    setupQueryMock(dataWithNullPRs)
    render(<ModuleIssueDetailsPage />)
    expect(screen.getByText('No linked pull requests.')).toBeInTheDocument()
  })

  it('renders placeholder avatar for interested user without avatarUrl', () => {
    const dataWithNoAvatarInterestedUser = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        interestedUsers: [
          {
            id: 'user2',
            login: 'user2',
            avatarUrl: null,
          },
        ],
      },
    }
    setupQueryMock(dataWithNoAvatarInterestedUser)
    render(<ModuleIssueDetailsPage />)
    const placeholderDivs = document.querySelectorAll(
      '[aria-hidden="true"].rounded-full.bg-gray-400'
    )
    expect(placeholderDivs.length).toBeGreaterThan(0)
  })

  it('handles null assignees, labels, and interestedUsers', () => {
    const dataWithNulls = {
      managementModule: {
        ...mockIssueData.managementModule,
        interestedUsers: null,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          assignees: null,
          labels: null,
        },
      },
    }
    setupQueryMock(dataWithNulls)
    render(<ModuleIssueDetailsPage />)

    expect(screen.getByText('Test Issue Title')).toBeInTheDocument()
  })

  it('does not trigger mutations when they are already in progress', () => {
    const assignIssue = jest.fn()
    const unassignIssue = jest.fn()
    const setTaskDeadlineMutation = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()

    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      assignIssue,
      unassignIssue,
      setTaskDeadlineMutation,
      assigning: true,
      unassigning: true,
      settingDeadline: true,
      isEditingDeadline: true,
      deadlineInput: '2025-01-01',
      setDeadlineInput: jest.fn(),
    })

    setupQueryMock(mockIssueData)
    render(<ModuleIssueDetailsPage />)

    const interestedUsersHeading = screen.getByRole('heading', { name: /Interested Users/i })
    const userGrid = interestedUsersHeading.nextElementSibling
    const assignButton = within(userGrid as HTMLElement).getByRole('button', { name: /Assign/i })

    fireEvent.click(assignButton)
    expect(assignIssue).not.toHaveBeenCalled()

    const unassignButton = screen.getByRole('button', { name: /Unassign/i })
    fireEvent.click(unassignButton)
    expect(unassignIssue).not.toHaveBeenCalled()

    const dateInputEl = screen.getByDisplayValue('2025-01-01')
    fireEvent.change(dateInputEl, { target: { value: '2025-02-02' } })
    expect(setTaskDeadlineMutation).not.toHaveBeenCalled()
  })

  it('does not trigger mutations when issueId is missing', () => {
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId: '',
    })
    const assignIssue = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()

    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      assignIssue,
      assigning: false,
    })

    setupQueryMock(mockIssueData)
    render(<ModuleIssueDetailsPage />)

    const interestedUsersHeading = screen.getByRole('heading', { name: /Interested Users/i })
    const userGrid = interestedUsersHeading.nextElementSibling
    const assignButton = within(userGrid as HTMLElement).getByRole('button', { name: /Assign/i })
    fireEvent.click(assignButton)
    expect(assignIssue).not.toHaveBeenCalled()
  })

  it('does not open date picker when canEditDeadline is false', () => {
    const setIsEditingDeadline = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      setIsEditingDeadline,
    })

    const noAssigneesData = {
      ...mockIssueData,
      managementModule: {
        ...mockIssueData.managementModule,
        issueById: {
          ...mockIssueData.managementModule.issueById,
          assignees: [],
        },
      },
    }
    setupQueryMock(noAssigneesData)
    render(<ModuleIssueDetailsPage />)

    const deadlineButton = screen.getByRole('button', { name: /No deadline set/i })
    fireEvent.click(deadlineButton)
    expect(setIsEditingDeadline).not.toHaveBeenCalled()
  })

  describe('Authorization', () => {
    it('renders the issue for a user with access', () => {
      setupQueryMock()
      render(<ModuleIssueDetailsPage />)

      expect(screen.getByText('Test Issue Title')).toBeInTheDocument()
    })

    it('denies access when the query is forbidden', () => {
      setupQueryMockError(forbiddenError as unknown as Error)
      render(<ModuleIssueDetailsPage />)

      expect(screen.getByText('Access Denied')).toBeInTheDocument()
      expect(screen.getByText('You do not have permission to view this issue.')).toBeInTheDocument()
      const assignButtons = screen.queryAllByRole('button', { name: /Assign/i })
      expect(assignButtons.length).toBe(0)
    })
  })
  describe('Mentee view', () => {
    beforeEach(() => {
      mockUseSession.mockReturnValue({
        data: {
          user: { login: 'mentee1', isLeader: false, isMentor: false },
          expires: '2099-01-01T00:00:00.000Z',
        },
        status: 'authenticated',
      })
    })

    it('renders the issue view for a mentee without management controls', async () => {
      setupQueryMock(menteeIssueView({ title: 'My Issue', body: 'Issue body' }))
      render(<ModuleIssueDetailsPage />)
      await waitFor(() => {
        expect(screen.getByText('My Issue')).toBeInTheDocument()
      })
      expect(screen.queryByRole('button', { name: /Unassign/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: /Interested Users/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: /Pull Requests/i })).not.toBeInTheDocument()
    })

    it('shows issue not found for a mentee when issueById is null', async () => {
      setupQueryMock({
        managementModule: { ...menteeIssueView().managementModule, issueById: null },
      })
      render(<ModuleIssueDetailsPage />)
      await waitFor(() => {
        expect(screen.getByText('Issue Not Found')).toBeInTheDocument()
      })
    })
  })
})
it('renders mentee issue view for merged issue', async () => {
  setupQueryMock(menteeIssueView({ title: 'Merged Issue', state: 'closed', isMerged: true }))
  render(<ModuleIssueDetailsPage />)
  await waitFor(() => {
    expect(screen.getByText('Merged Issue')).toBeInTheDocument()
  })
})

it('renders mentee issue view with deadline management enabled', async () => {
  setupQueryMock(
    menteeIssueView(
      { title: 'Deadline Issue' },
      {
        menteeCanManageDeadlines: true,
        taskDeadline: '2026-12-01T00:00:00Z',
        taskAssignedAt: '2026-01-01T00:00:00Z',
      }
    )
  )
  render(<ModuleIssueDetailsPage />)
  await waitFor(() => {
    expect(screen.getByText('Deadline Issue')).toBeInTheDocument()
  })
})

describe('Mentee deadline management', () => {
  beforeEach(() => {
    mockUseSession.mockReturnValue({
      data: {
        user: { login: 'mentee1', isLeader: false, isMentor: false },
        expires: '2099-01-01T00:00:00.000Z',
      },
      status: 'authenticated',
    })
  })

  it('enables the deadline control when the module allows it and the mentee is assigned', async () => {
    setupQueryMock(
      menteeIssueView({ title: 'Editable Deadline Issue' }, { menteeCanManageDeadlines: true })
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Editable Deadline Issue')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /No deadline set/i })).not.toBeDisabled()
  })

  it('keeps the deadline read-only for a mentee on an issue with multiple assignees', async () => {
    setupQueryMock(
      menteeIssueView(
        {
          title: 'Shared Deadline Issue',
          assignees: [
            { id: '1', login: 'mentee1', name: 'Mentee', avatarUrl: '' },
            { id: '2', login: 'mentee2', name: 'Other Mentee', avatarUrl: '' },
          ],
        },
        { menteeCanManageDeadlines: true }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Shared Deadline Issue')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeDisabled()
    expect(screen.getByText(/only a mentor can change its deadline/i)).toBeInTheDocument()
  })

  it('does not show the shared-issue hint to a sole-assignee mentee', async () => {
    setupQueryMock(
      menteeIssueView({ title: 'Solo Deadline Issue' }, { menteeCanManageDeadlines: true })
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Solo Deadline Issue')).toBeInTheDocument()
    })
    expect(screen.queryByText(/only a mentor can change its deadline/i)).not.toBeInTheDocument()
  })

  it('keeps the deadline control disabled when the module disallows it', async () => {
    setupQueryMock(menteeIssueView({ title: 'Locked Deadline Issue' }))
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Locked Deadline Issue')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeDisabled()
  })

  it('enters edit mode when an allowed mentee clicks the deadline', async () => {
    const setIsEditingDeadline = jest.fn()
    const setDeadlineInput = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      setIsEditingDeadline,
      setDeadlineInput,
    })
    setupQueryMock(
      menteeIssueView({ title: 'Edit Deadline Issue' }, { menteeCanManageDeadlines: true })
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Edit Deadline Issue')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /No deadline set/i }))
    await waitFor(() => {
      expect(setIsEditingDeadline).toHaveBeenCalledWith(true)
    })
  })

  it('does not let a mentee clear the deadline', async () => {
    const clearTaskDeadlineMutation = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      isEditingDeadline: true,
      deadlineInput: '2026-12-25',
      clearTaskDeadlineMutation,
    })
    setupQueryMock(
      menteeIssueView(
        { title: 'No Clear Issue' },
        { menteeCanManageDeadlines: true, taskDeadline: '2026-12-25T00:00:00Z' }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('No Clear Issue')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByDisplayValue('2026-12-25'), { target: { value: '' } })
    expect(clearTaskDeadlineMutation).not.toHaveBeenCalled()
  })

  it('saves the deadline when the mentee picks a date', async () => {
    const setTaskDeadlineMutation = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      isEditingDeadline: true,
      deadlineInput: '',
      setTaskDeadlineMutation,
    })
    setupQueryMock(
      menteeIssueView({ title: 'Save Deadline Issue' }, { menteeCanManageDeadlines: true })
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Save Deadline Issue')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByDisplayValue(''), { target: { value: '2026-12-25' } })
    await waitFor(() => {
      expect(setTaskDeadlineMutation).toHaveBeenCalledWith({
        variables: expect.objectContaining({
          deadlineAt: new Date(Date.UTC(2026, 11, 25, 23, 59, 59, 999)).toISOString(),
        }),
      })
    })
  })
  it('updates the deadline input as the mentee types', async () => {
    const setDeadlineInput = jest.fn()
    const baseMocks = (useIssueMutations as jest.Mock)()
    mockUseIssueMutations.mockReturnValue({
      ...baseMocks,
      isEditingDeadline: true,
      deadlineInput: '',
      setDeadlineInput,
    })
    setupQueryMock(
      menteeIssueView({ title: 'Date Input Issue' }, { menteeCanManageDeadlines: true })
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Date Input Issue')).toBeInTheDocument())
    const dateInput = screen.getByDisplayValue('')
    fireEvent.change(dateInput, { target: { value: '2026-12-01' } })
    expect(setDeadlineInput).toHaveBeenCalledWith('2026-12-01')
  })
})

it('shows deadline in gray for mentee view when issue is closed', async () => {
  mockUseSession.mockReturnValue({
    data: {
      user: { login: 'mentee1', isLeader: false, isMentor: false },
      expires: '2099-01-01T00:00:00.000Z',
    },
    status: 'authenticated',
  })
  setupQueryMock(
    menteeIssueView(
      { title: 'Closed Deadline Issue', state: 'closed' },
      { taskDeadline: '2025-01-01T00:00:00Z', taskAssignedAt: '2024-01-01T00:00:00Z' }
    )
  )
  render(<ModuleIssueDetailsPage />)
  await waitFor(() => expect(screen.getByText('Closed Deadline Issue')).toBeInTheDocument())
  const deadlineEl = document.querySelector('.text-gray-600')
  expect(deadlineEl).toBeInTheDocument()
})

describe('PR pagination edge cases', () => {
  const makePRs = (count: number) =>
    Array.from({ length: count }, (_, i) => ({
      id: `pr-${i}`,
      title: `PR ${i + 1}`,
      url: `https://github.com/pr/${i}`,
      state: 'open',
      mergedAt: null,
      createdAt: new Date().toISOString(),
      author: { login: `user${i}`, avatarUrl: 'https://github.com/avatar.png' },
    }))

  beforeEach(() => {
    jest.clearAllMocks()
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId: 'SXNzdWVOb2RlOjEyMw%3D%3D',
    })
    mockUseIssueMutations.mockReturnValue({
      assignIssue: jest.fn(),
      unassignIssue: jest.fn(),
      setTaskDeadlineMutation: jest.fn(),
      clearTaskDeadlineMutation: jest.fn(),
      assigning: false,
      unassigning: false,
      settingDeadline: false,
      clearingDeadline: false,
      isEditingDeadline: false,
      setIsEditingDeadline: jest.fn(),
      deadlineInput: '',
      setDeadlineInput: jest.fn(),
    })
    mockUseSession.mockReturnValue({
      data: {
        user: { login: 'test-user', isLeader: true, isMentor: false },
        expires: '2099-01-01T00:00:00.000Z',
      },
      status: 'authenticated',
    })
  })

  const setupPRMock = (
    prs: object[],
    fetchMore: (opts: {
      updateQuery: (prev: unknown, next: { fetchMoreResult: unknown }) => unknown
    }) => Promise<unknown>
  ) => {
    mockUseQuery.mockImplementation((query: unknown) => {
      if (query === GetManagementProgramAdminsAndModulesDocument)
        return { data: mockAccessData, loading: false, error: undefined }
      if (query === GetManagementModuleIssueViewDocument)
        return {
          data: {
            managementModule: {
              ...mockIssueData.managementModule,
              issueById: { ...mockIssueData.managementModule.issueById, pullRequests: prs },
            },
          },
          loading: false,
          error: undefined,
          fetchMore,
        }
      return { data: undefined, loading: false, error: undefined }
    })
  }

  it('does not append PRs when fetchMore returns empty list', async () => {
    const prs = makePRs(4)
    setupPRMock(
      prs,
      (opts: { updateQuery: (prev: unknown, next: { fetchMoreResult: unknown }) => unknown }) => {
        opts.updateQuery(
          {
            managementModule: {
              ...mockIssueData.managementModule,
              issueById: { ...mockIssueData.managementModule.issueById, pullRequests: prs },
            },
          },
          { fetchMoreResult: { managementModule: { issueById: { pullRequests: [] } } } }
        )
        return Promise.resolve({})
      }
    )
    render(<ModuleIssueDetailsPage />)
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Show more/i }))
    })
    expect(screen.queryByText('PR 5')).not.toBeInTheDocument()
  })

  it('hides Show more when fetchMore returns fewer than limit PRs', async () => {
    const prs = makePRs(4)
    const extraPRs = [{ ...makePRs(1)[0], id: 'extra-0', title: 'Extra PR' }]
    let currentPRs = prs
    mockUseQuery.mockImplementation((query: unknown) => {
      if (query === GetManagementProgramAdminsAndModulesDocument)
        return { data: mockAccessData, loading: false, error: undefined }
      if (query === GetManagementModuleIssueViewDocument)
        return {
          data: {
            managementModule: {
              ...mockIssueData.managementModule,
              issueById: {
                ...mockIssueData.managementModule.issueById,
                pullRequests: currentPRs,
              },
            },
          },
          loading: false,
          error: undefined,
          fetchMore: (opts: {
            updateQuery: (prev: unknown, next: { fetchMoreResult: unknown }) => unknown
          }) => {
            currentPRs = [...prs, ...extraPRs]
            opts.updateQuery(
              {
                managementModule: {
                  ...mockIssueData.managementModule,
                  issueById: {
                    ...mockIssueData.managementModule.issueById,
                    pullRequests: prs,
                  },
                },
              },
              {
                fetchMoreResult: {
                  managementModule: { issueById: { pullRequests: extraPRs } },
                },
              }
            )
            return Promise.resolve({})
          },
        }
      return { data: undefined, loading: false, error: undefined }
    })
    render(<ModuleIssueDetailsPage />)
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Show more/i }))
    })
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /Show more/i })).not.toBeInTheDocument()
    })
  })

  it('collapses PR list when Show less is clicked', async () => {
    setupPRMock(makePRs(6), jest.fn().mockResolvedValue({}))
    render(<ModuleIssueDetailsPage />)
    expect(screen.queryByText('PR 5')).not.toBeInTheDocument()
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Show more/i }))
    })
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Show less/i })).toBeInTheDocument()
    )
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Show less/i }))
    })
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Show more/i })).toBeInTheDocument()
    )
  })
})

describe('Mentee issue status badges', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    mockUseParams.mockReturnValue({
      programKey: 'prog1',
      moduleKey: 'mod1',
      issueId: 'SXNzdWVOb2RlOjEyMw%3D%3D',
    })
    mockUseIssueMutations.mockReturnValue({
      assignIssue: jest.fn(),
      unassignIssue: jest.fn(),
      setTaskDeadlineMutation: jest.fn(),
      clearTaskDeadlineMutation: jest.fn(),
      assigning: false,
      unassigning: false,
      settingDeadline: false,
      clearingDeadline: false,
      isEditingDeadline: false,
      setIsEditingDeadline: jest.fn(),
      deadlineInput: '',
      setDeadlineInput: jest.fn(),
    })
    mockUseSession.mockReturnValue({
      data: {
        user: { login: 'mentee1', isLeader: false, isMentor: false },
        expires: '2099-01-01T00:00:00.000Z',
      },
      status: 'authenticated',
    })
  })

  const setupMenteeIssueMock = (state: string, isMerged: boolean) => {
    setupQueryMock(menteeIssueView({ title: 'Status Issue', state, isMerged }))
  }

  it('shows Merged badge for mentee view when issue is merged', async () => {
    setupMenteeIssueMock('closed', true)
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Status Issue')).toBeInTheDocument())
    expect(screen.getByText('Merged')).toBeInTheDocument()
  })

  it('shows Closed badge for mentee view when issue is closed and not merged', async () => {
    setupMenteeIssueMock('closed', false)
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Status Issue')).toBeInTheDocument())
    expect(screen.getAllByText('Closed')[0]).toBeInTheDocument()
  })

  it('disables issue management actions for non-mentor program admins', async () => {
    setupQueryMock(
      menteeIssueView(
        { title: 'Admin Read Only Issue' },
        {
          isMentor: false,
          userRole: 'admin',
          menteeCanManageDeadlines: true,
          interestedUsers: [{ id: 'user2', login: 'user2', avatarUrl: '' }],
        }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Admin Read Only Issue')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Unassign/i })).not.toBeInTheDocument()
    expect(screen.queryByText('Interested Users')).not.toBeInTheDocument()
  })

  it('keeps mentor issue management actions for dual-role admin and mentor', async () => {
    setupQueryMock(
      menteeIssueView(
        { title: 'Dual Role Issue' },
        {
          isMentor: true,
          userRole: 'admin',
          interestedUsers: [{ id: 'user2', login: 'user2', avatarUrl: '' }],
        }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Dual Role Issue')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeEnabled()
    expect(screen.getByRole('button', { name: /Unassign @mentee1/i })).toBeInTheDocument()
    expect(screen.getByText('Interested Users')).toBeInTheDocument()
  })

  it('preserves mentee deadline editing for dual-role admin and sole-assignee mentee', async () => {
    setupQueryMock(
      menteeIssueView(
        { title: 'Dual Role Admin Mentee Issue' },
        {
          isMentee: true,
          isMentor: false,
          userRole: 'admin',
          menteeCanManageDeadlines: true,
          interestedUsers: [{ id: 'user2', login: 'user2', avatarUrl: '' }],
        }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() => expect(screen.getByText('Dual Role Admin Mentee Issue')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeEnabled()
    expect(screen.queryByRole('button', { name: /Unassign/i })).not.toBeInTheDocument()
    expect(screen.queryByText('Interested Users')).not.toBeInTheDocument()
  })

  it('keeps mentor view and omits shared-deadline lock for dual-role mentor and mentee', async () => {
    setupQueryMock(
      menteeIssueView(
        {
          title: 'Dual Role Mentor Mentee Issue',
          assignees: [
            { id: '1', login: 'mentee1', name: 'Mentee', avatarUrl: '' },
            { id: '2', login: 'mentee2', name: 'Other Mentee', avatarUrl: '' },
          ],
        },
        {
          isMentee: true,
          isMentor: true,
          userRole: 'mentor',
          menteeCanManageDeadlines: true,
          interestedUsers: [{ id: 'user2', login: 'user2', avatarUrl: '' }],
        }
      )
    )
    render(<ModuleIssueDetailsPage />)
    await waitFor(() =>
      expect(screen.getByText('Dual Role Mentor Mentee Issue')).toBeInTheDocument()
    )
    expect(screen.getByRole('button', { name: /No deadline set/i })).toBeEnabled()
    expect(screen.queryByText(/only a mentor can change its deadline/i)).not.toBeInTheDocument()
    expect(screen.getByText('Pull Requests')).toBeInTheDocument()
    expect(screen.getByText('Interested Users')).toBeInTheDocument()
  })
})
