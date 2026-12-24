import { render, screen, waitFor } from '@testing-library/react'
import { axe } from 'jest-axe'
import { useTheme } from 'next-themes'
import type { ReactNode } from 'react'
import { FaChartPie } from 'react-icons/fa'
import DonutBarChart from 'components/DonutBarChart'

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <actual.ResponsiveContainer width={500} height={250}>
        {children}
      </actual.ResponsiveContainer>
    ),
  }
})

describe.each([
  { theme: 'light', name: 'light' },
  { theme: 'dark', name: 'dark' },
])('DonutBarChart a11y ($name theme)', ({ theme }) => {
  beforeEach(() => {
    ;(useTheme as jest.Mock).mockReturnValue({ theme, setTheme: jest.fn() })
    document.documentElement.classList.toggle('dark', theme === 'dark')
  })
  it('should not have any accessibility violations', async () => {
    const { container } = render(
      <DonutBarChart icon={FaChartPie} title="Test Chart" series={[50, 30, 20]} />
    )

    await waitFor(() => {
      expect(container.querySelector('svg.recharts-surface')).toBeInTheDocument()
      expect(screen.getByText('Healthy')).toBeInTheDocument()
    })
    const results = await axe(container)

    expect(results).toHaveNoViolations()
  })
})
