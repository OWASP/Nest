import { useQuery } from '@apollo/client/react'
import { mockProjectsDashboardMetricsDetailsData } from '@mockData/mockProjectsDashboardMetricsDetailsData'
import { render, screen, waitFor } from '@testing-library/react'
import { axe } from 'jest-axe'
import { useTheme } from 'next-themes'
import type { ReactNode } from 'react'
import ProjectHealthMetricsDetails from 'app/projects/dashboard/metrics/[projectKey]/page'

jest.mock('@apollo/client/react', () => ({
  useQuery: jest.fn(),
}))

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <actual.ResponsiveContainer width={500} height={300}>
        {children}
      </actual.ResponsiveContainer>
    ),
  }
})

jest.mock('hooks/useDjangoSession', () => ({
  useDjangoSession: () => ({
    isSyncing: false,
  }),
}))

describe.each([
  { theme: 'light', name: 'light' },
  { theme: 'dark', name: 'dark' },
])('ProjectHealthDashboardMetricsDetailsPage Accessibility ($name theme)', ({ theme }) => {
  beforeEach(() => {
    ;(useTheme as jest.Mock).mockReturnValue({ theme, setTheme: jest.fn() })
    document.documentElement.classList.toggle('dark', theme === 'dark')
  })
  it('should have no accessibility violations', async () => {
    ;(useQuery as unknown as jest.Mock).mockReturnValue({
      data: mockProjectsDashboardMetricsDetailsData,
      loading: false,
      error: null,
    })

    const { container } = render(<ProjectHealthMetricsDetails />)

    const headers = [
      'Days Metrics',
      'Issues',
      'Stars',
      'Forks',
      'Contributors',
      'Releases',
      'Open Pull Requests',
      'Health',
      'Score',
    ]
    const metrics = mockProjectsDashboardMetricsDetailsData.project.healthMetricsLatest
    await waitFor(() => {
      for (const header of headers) {
        expect(screen.getByText(header)).toBeInTheDocument()
      }
      expect(screen.getByText(metrics.projectName)).toBeInTheDocument()
      expect(screen.getByText(metrics.score.toString())).toBeInTheDocument()
      expect(container.querySelectorAll('svg.recharts-surface').length).toBeGreaterThan(0)
    })

    const results = await axe(container)
    expect(results).toHaveNoViolations()
  }, 15000)
})
