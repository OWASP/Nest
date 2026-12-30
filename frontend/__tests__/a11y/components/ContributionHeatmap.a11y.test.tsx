import { render, screen } from '@testing-library/react'
import { axe } from 'jest-axe'
import { useTheme } from 'next-themes'

import ContributionHeatmap from 'components/ContributionHeatmap'

const mockData: Record<string, number> = {
  '2024-01-01': 5,
  '2024-01-02': 8,
  '2024-01-03': 12,
  '2024-01-04': 15,
  '2024-01-05': 0,
  '2024-01-08': 3,
  '2024-01-15': 20,
}
const defaultProps = {
  contributionData: mockData,
  startDate: '2024-01-01',
  endDate: '2024-01-31',
}

describe.each([
  { theme: 'light', name: 'light' },
  { theme: 'dark', name: 'dark' },
])('ContributionHeatmap Accessibility ($name theme)', ({ theme }) => {
  beforeEach(() => {
    ;(useTheme as jest.Mock).mockReturnValue({ theme, setTheme: jest.fn() })
    document.documentElement.classList.toggle('dark', theme === 'dark')
  })
  it.each(['default', 'medium', 'compact'] as const)(
    'exposes the period and legend without accessibility violations in the %s variant',
    async (variant) => {
      const { container } = render(
        <ContributionHeatmap {...defaultProps} variant={variant} unit="message" />
      )

      await screen.findByRole('region', { name: /Activity calendar/i })
      expect(screen.getByText('Displayed period:')).toBeInTheDocument()
      expect(screen.getByText('Jan 1 — 31, 2024')).toBeInTheDocument()
      expect(
        screen.getByRole('list', { name: 'Daily message counts, from less to more' })
      ).toBeInTheDocument()
      expect(screen.getByText('13+ messages per day')).toBeInTheDocument()

      const results = await axe(container)

      expect(results).toHaveNoViolations()
    }
  )

  it('should not have any accessibility violations when title is provided', async () => {
    const { container } = render(<ContributionHeatmap {...defaultProps} title="Test Title" />)

    const results = await axe(container)

    expect(results).toHaveNoViolations()
  })
})
