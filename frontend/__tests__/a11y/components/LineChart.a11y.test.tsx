import { render } from '@testing-library/react'
import { axe } from 'jest-axe'
import { useTheme } from 'next-themes'
import type { ReactNode } from 'react'
import type { LineChartSeries } from 'types/healthMetrics'
import LineChart from 'components/LineChart'

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <actual.ResponsiveContainer width={500} height={200}>
        {children}
      </actual.ResponsiveContainer>
    ),
  }
})

const defaultProps = {
  title: 'Test Chart',
  series: [
    {
      name: 'Test Series',
      data: [10, 20, 30, 40, 50],
    },
  ] as LineChartSeries[],
}

describe.each([
  { theme: 'light', name: 'light' },
  { theme: 'dark', name: 'dark' },
])('LineChart a11y ($name theme)', ({ theme }) => {
  beforeEach(() => {
    ;(useTheme as jest.Mock).mockReturnValue({ theme, setTheme: jest.fn() })
    document.documentElement.classList.toggle('dark', theme === 'dark')
  })
  it('should not have any accessibility violations', async () => {
    const { container } = render(<LineChart {...defaultProps} />)

    expect(container.querySelector('svg.recharts-surface')).toBeInTheDocument()
    const results = await axe(container)

    expect(results).toHaveNoViolations()
  })
})
