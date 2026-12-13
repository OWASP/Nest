import { useQuery } from '@apollo/client/react'
import { addToast } from '@heroui/toast'
import { mockProjectDetailsData } from '@mockData/mockProjectDetailsData'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { render } from 'wrappers/testUtil'
import ProjectDetailsPage from 'app/projects/[projectKey]/page'

interface HeatmapChartProps {
  type?: string
  series?: Array<{ data: Array<{ date: string; y: number | null }> }>
}

const mockHeatmapChart = jest.fn<void, [HeatmapChartProps]>()

jest.mock('@apollo/client/react', () => ({
  ...jest.requireActual('@apollo/client/react'),
  useQuery: jest.fn(),
}))

jest.mock('@heroui/toast', () => ({
  addToast: jest.fn(),
}))

jest.mock('react-apexcharts', () => {
  return {
    __esModule: true,
    default: (props: HeatmapChartProps) => {
      if (props.type === 'heatmap') mockHeatmapChart(props)
      return <div data-testid="mock-apexcharts">Mock ApexChart</div>
    },
  }
})

const mockRouter = {
  push: jest.fn(),
}

jest.mock('next/navigation', () => ({
  ...jest.requireActual('next/navigation'),
  useRouter: jest.fn(() => mockRouter),
  useParams: () => ({ projectKey: 'test-project' }),
}))

jest.mock('utils/env.client', () => ({
  IS_PROJECT_HEALTH_ENABLED: true,
}))

jest.mock('components/SubscribeButton', () => {
  return function MockSubscribeButton() {
    return <button data-testid="subscribe-button">Subscribe</button>
  }
})

const mockError = {
  error: new Error('GraphQL error'),
}

describe('ProjectDetailsPage', () => {
  beforeEach(() => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      loading: false,
      error: null,
    })
  })

  afterEach(() => {
    jest.clearAllMocks()
  })

  test('renders loading state', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: null,
      error: null,
      loading: true,
    })

    render(<ProjectDetailsPage />)

    const loadingSpinner = screen.getAllByAltText('Loading indicator')
    await waitFor(() => {
      expect(loadingSpinner.length).toBeGreaterThan(0)
    })
  })

  test('renders project details when data is available', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
      expect(screen.getByText('Lab')).toBeInTheDocument()
      expect(screen.getByText('Feb 7, 2025')).toBeInTheDocument()
    })
    expect(screen.getByText('2.2K Stars')).toBeInTheDocument()
    expect(screen.getByText('10 Forks')).toBeInTheDocument()
    expect(screen.getByText('10 Issues')).toBeInTheDocument()
  })

  test('renders error message when GraphQL request fails', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: null,
      error: mockError,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => screen.getByText('Error loading project'))
    expect(screen.getByText('Error loading project')).toBeInTheDocument()
    expect(addToast).toHaveBeenCalledWith({
      description: 'An unexpected server error occurred.',
      title: 'Server Error',
      timeout: 5000,
      shouldShowTimeoutProgress: true,
      color: 'danger',
      variant: 'solid',
    })
  })

  test('toggles contributors list when show more/less is clicked', async () => {
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Contributor 12')).toBeInTheDocument()
      expect(screen.queryByText('Contributor 13')).not.toBeInTheDocument()
    })

    const showMoreButton = screen.getByRole('button', { name: /Show more/i })
    fireEvent.click(showMoreButton)

    await waitFor(() => {
      expect(screen.getByText('Contributor 13')).toBeInTheDocument()
      expect(screen.getByText('Contributor 14')).toBeInTheDocument()
      expect(screen.getByText('Contributor 15')).toBeInTheDocument()
    })

    const showLessButton = screen.getByRole('button', { name: /Show less/i })
    fireEvent.click(showLessButton)

    await waitFor(() => {
      expect(screen.queryByText('Contributor 13')).not.toBeInTheDocument()
    })
  })

  test('navigates to user page when contributor is clicked', async () => {
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Contributor 1')).toBeInTheDocument()
    })

    const contributorLink = screen.getByText('Contributor 1').closest('a')
    expect(contributorLink).toHaveAttribute('href', '/members/contributor1')
  })

  test('Recent issues are rendered correctly', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      const issues = mockProjectDetailsData.project.recentIssues

      for (const issue of issues) {
        expect(screen.getByText(issue.title)).toBeInTheDocument()
        expect(screen.getByText(issue.repositoryName)).toBeInTheDocument()
      }
    })
  })

  test('Displays health metrics section', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
    })
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText(/Issues Trend/)).toBeInTheDocument()
      expect(screen.getByText(/Pull Requests Trend/)).toBeInTheDocument()
      expect(screen.getByText(/Stars Trend/)).toBeInTheDocument()
      expect(screen.getByText(/Forks Trend/)).toBeInTheDocument()
      expect(screen.getByText(/Days Since Last Commit and Release/)).toBeInTheDocument()
    })
  })

  test('Handles case when no data is available', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: { project: null },
      error: null,
      loading: false,
    })
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Project not found')).toBeInTheDocument()
    })
  })

  test('handles undefined data gracefully', () => {
    const setRecentReleasesMock = jest.fn()
    const setRecentIssuesMock = jest.fn()

    act(() => {
      const data = undefined

      setRecentReleasesMock(data?.project?.recentReleases)
      setRecentIssuesMock(data?.project?.recentIssues)
    })

    expect(setRecentReleasesMock).toHaveBeenCalledWith(undefined)
    expect(setRecentIssuesMock).toHaveBeenCalledWith(undefined)
  })

  test('renders project details with correct capitalization', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      const levelElement = screen.getByText(/Level:/)
      expect(levelElement).toBeInTheDocument()
      const levelValueElement = within(levelElement.parentElement).getByText('Lab')
      expect(levelValueElement).toBeInTheDocument()

      const typeElement = screen.getByText(/Type:/)
      expect(typeElement).toBeInTheDocument()
      const typeValueElement = within(typeElement.parentElement).getByText('Tool')
      expect(typeValueElement).toBeInTheDocument()
    })
  })

  test('handles missing project stats gracefully', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        project: {
          ...mockProjectDetailsData.project,
          contributorsCount: 0,
          forksCount: 0,
          issuesCount: 0,
          starsCount: 0,
        },
      },
      error: null,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('No Contributors')).toBeInTheDocument()
      expect(screen.getByText('No Forks')).toBeInTheDocument()
      expect(screen.getByText('No Issues')).toBeInTheDocument()
      expect(screen.getByText('No Stars')).toBeInTheDocument()
    })
  })

  test('renders pull requests section correctly', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Pull Request 1')).toBeInTheDocument()
      expect(screen.getByText('Test Pull Request 2')).toBeInTheDocument()
    })
  })

  test('renders milestones section correctly', async () => {
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      const recentMilestones = mockProjectDetailsData.project.recentMilestones

      for (const milestone of recentMilestones) {
        expect(screen.getByText(milestone.title)).toBeInTheDocument()
        expect(screen.getByText(milestone.repositoryName)).toBeInTheDocument()
        expect(screen.getByText(`${milestone.openIssuesCount} open`)).toBeInTheDocument()
        expect(screen.getByText(`${milestone.closedIssuesCount} closed`)).toBeInTheDocument()
      }
    })
  })
  test('renders project stats correctly', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('2.2K Stars')).toBeInTheDocument()
      expect(screen.getByText('10 Forks')).toBeInTheDocument()
      expect(screen.getByText('1.2K Contributors')).toBeInTheDocument()
      expect(screen.getByText('3 Repositories')).toBeInTheDocument()
      expect(screen.getByText('10 Issues')).toBeInTheDocument()
    })
  })
  test('renders project sponsor block correctly', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Want to become a sponsor?')).toBeInTheDocument()
      expect(screen.getByText(`Sponsor ${mockProjectDetailsData.project.name}`)).toBeInTheDocument()
    })
  })

  test('renders leaders block from entityLeaders', async () => {
    render(<ProjectDetailsPage />)
    await waitFor(() => {
      expect(screen.getByText('Leaders')).toBeInTheDocument()
      expect(screen.getByText('Alice')).toBeInTheDocument()
      expect(screen.getByText('Project Leader')).toBeInTheDocument()
    })
  })

  test('renders channel link with platform icon and expected Slack URL', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      const channelLink = screen.getByRole('link', { name: 'slack channel #project-security' })
      expect(channelLink).toHaveAttribute('href', 'https://owasp.slack.com/archives/C456DEF')
      expect(channelLink).toHaveAttribute('target', '_blank')
      expect(channelLink).toHaveAttribute('rel', 'noopener noreferrer')
      expect(screen.getByText(/Channels/)).toBeInTheDocument()
    })
  })

  test('does not render channel links when entityChannels is empty or missing', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          entityChannels: [],
        },
      },
      error: null,
    })
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
    expect(screen.queryByText(/Channels/)).not.toBeInTheDocument()
  })

  test.each([undefined, {}, { '2024-01': 85, invalid: 0 }])(
    'keeps counters without inventing a calendar when usable dates are missing (%j)',
    async (contributionData) => {
      ;(useQuery as unknown as jest.Mock).mockReturnValue({
        data: {
          ...mockProjectDetailsData,
          project: {
            ...mockProjectDetailsData.project,
            contributionStats: {
              commits: 50,
              pullRequests: 20,
              issues: 10,
              releases: 5,
              total: 85,
            },
            contributionData,
          },
        },
        error: null,
        loading: false,
      })

      render(<ProjectDetailsPage />)

      await waitFor(() => {
        expect(screen.getByText('Test Project')).toBeInTheDocument()
      })
      const activity = screen.getByText('Project Contribution Activity').closest('section')
      if (!activity) throw new Error('The contribution summary has not rendered')
      expect(within(activity).getByText('Total').nextElementSibling).toHaveTextContent(/^85$/)
      expect(screen.queryByText('Displayed period:')).not.toBeInTheDocument()
      expect(mockHeatmapChart).not.toHaveBeenCalled()
    }
  )

  test('uses the saved reporting period for the project calendar', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          contributionStats: {
            commits: 2,
            pullRequests: 0,
            issues: 0,
            total: 2,
            startAt: '2024-01-01T12:00:00Z',
            endAt: '2024-01-31T12:00:00Z',
          },
          contributionData: { '2024-01-02': 1, '2024-01-30': 1 },
        },
      },
      error: null,
      loading: false,
    })
    render(<ProjectDetailsPage />)
    await waitFor(() => expect(mockHeatmapChart).toHaveBeenCalled())
    expect(screen.getByText('Jan 1 — 31, 2024')).toBeVisible()
    const cells = mockHeatmapChart.mock.lastCall?.[0].series?.flatMap((day) => day.data)
    expect(cells?.reduce((sum, point) => sum + (point.y ?? 0), 0)).toBe(2)
  })

  test('renders contribution activity when only contributionData is provided', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          contributionStats: undefined,
          contributionData: {
            '2024-01': 10,
            '2024-02': 20,
          },
        },
      },
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
  })

  test('keeps October 20 activity counted in the summary inside the heatmap (#5742)', async () => {
    jest.useFakeTimers({ now: new Date('2026-10-22T12:00:00Z') })
    try {
      ;(useQuery as unknown as jest.Mock).mockReturnValue({
        data: {
          ...mockProjectDetailsData,
          project: {
            ...mockProjectDetailsData.project,
            contributionStats: {
              commits: 2,
              pullRequests: 0,
              issues: 0,
              releases: 0,
              total: 2,
            },
            contributionData: { '2026-10-17': 1, '2026-10-20': 1 },
          },
        },
        error: null,
        loading: false,
      })

      render(<ProjectDetailsPage />)
      await waitFor(() => expect(mockHeatmapChart).toHaveBeenCalled())
      expect(screen.getByText('Oct 22, 2025 — 2026')).toBeVisible()

      const activity = screen.getByText('Project Contribution Activity').closest('section')
      if (!activity) throw new Error('The contribution summary has not rendered')
      const totalLabel = within(activity).getByText('Total')
      expect(totalLabel.nextElementSibling).toHaveTextContent(/^2$/)

      const series = mockHeatmapChart.mock.lastCall?.[0].series
      if (!series) throw new Error('The heatmap has no series')
      const cells = series.flatMap((day) => day.data)
      expect(cells.reduce((sum, point) => sum + (point.y ?? 0), 0)).toBe(2)
      expect(cells.find((point) => point.date === '2026-10-20')).toMatchObject({ y: 1 })
    } finally {
      jest.useRealTimers()
    }
  })

  test('does not render contribution activity when contributionStats total is 0 and no contributionData', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          contributionStats: {
            commits: 0,
            pullRequests: 0,
            issues: 0,
            releases: 0,
            total: 0,
          },
          contributionData: {},
        },
      },
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
  })

  test('renders the health score badge in the project header', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /health.*85.*score/i })).toBeInTheDocument()
    })
  })

  test('does not render the health score badge for an inactive project', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: { ...mockProjectDetailsData.project, isActive: false },
      },
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: /health.*score/i })).not.toBeInTheDocument()
  })

  test('does not render health metrics when healthMetricsList is empty', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          healthMetricsList: [],
        },
      },
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
      expect(screen.queryByText(/Issues Trend/)).not.toBeInTheDocument()
    })
  })

  test('does not render health metrics when healthMetricsList is null', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: {
        ...mockProjectDetailsData,
        project: {
          ...mockProjectDetailsData.project,
          healthMetricsList: null,
        },
      },
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument()
      expect(screen.queryByText(/Issues Trend/)).not.toBeInTheDocument()
    })
  })

  test('renders project URL as a link', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      const urlLink = screen.getByRole('link', { name: mockProjectDetailsData.project.url })
      expect(urlLink).toBeInTheDocument()
      expect(urlLink).toHaveAttribute('href', mockProjectDetailsData.project.url)
    })
  })

  test('renders tags section with languages and topics', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectDetailsData,
      error: null,
      loading: false,
    })

    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Python')).toBeInTheDocument()
      expect(screen.getByText('graphql')).toBeInTheDocument()
    })
  })

  test('renders repositories section correctly', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('Repo One')).toBeInTheDocument()
      expect(screen.getByText('Repo Two')).toBeInTheDocument()
    })
  })

  test('renders recent releases section correctly', async () => {
    render(<ProjectDetailsPage />)

    await waitFor(() => {
      expect(screen.getByText('v1.2.0')).toBeInTheDocument()
    })
  })
})
