import { fireEvent, render, screen } from '@testing-library/react'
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

describe('ContributionHeatmap', () => {
  const mockUseTheme = useTheme as jest.MockedFunction<typeof useTheme>

  beforeEach(() => {
    jest.clearAllMocks()
    mockUseTheme.mockReturnValue({
      theme: 'light',
      setTheme: jest.fn(),
      themes: ['light', 'dark'],
      systemTheme: 'light',
      resolvedTheme: 'light',
    })
  })

  it('renders non-interactive CSS grid cells, screen-reader summary, weekday labels, and legend', () => {
    const { container } = render(<ContributionHeatmap {...defaultProps} title="Activity" />)

    expect(screen.getByText('Activity')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: /Activity calendar/i })).toBeInTheDocument()
    expect(
      screen.getByText('63 contributions across 6 active days (Jan 1 — 31, 2024).')
    ).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByText('Mon')).toBeInTheDocument()
    expect(screen.getByText('Wed')).toBeInTheDocument()
    expect(screen.getByText('Fri')).toBeInTheDocument()
    expect(screen.getByText('Jan 1 — 31, 2024')).toBeInTheDocument()
    expect(screen.getByText('13+ contributions per day')).toBeInTheDocument()

    const jan1Cell = container.querySelector('[data-date="2024-01-01"]') as HTMLElement
    expect(jan1Cell).toHaveAttribute('data-count', '5')
    expect(jan1Cell).toHaveAttribute('role', 'img')
    expect(jan1Cell).toHaveAttribute('aria-label', 'Jan 1, 2024: 5 contributions')
    expect(jan1Cell).toHaveClass('bg-[#6C8EAB]', 'dark:bg-[#5A6F8A]')
  })

  it.each([
    { count: 0, lightClass: 'bg-[#E7E7E6]', darkClass: 'dark:bg-[#2C3A4D]' },
    { count: 1, lightClass: 'bg-[#7BA3C0]', darkClass: 'dark:bg-[#4A5F7A]' },
    { count: 4, lightClass: 'bg-[#7BA3C0]', darkClass: 'dark:bg-[#4A5F7A]' },
    { count: 5, lightClass: 'bg-[#6C8EAB]', darkClass: 'dark:bg-[#5A6F8A]' },
    { count: 8, lightClass: 'bg-[#6C8EAB]', darkClass: 'dark:bg-[#5A6F8A]' },
    { count: 9, lightClass: 'bg-[#5C7BA2]', darkClass: 'dark:bg-[#6A7F9A]' },
    { count: 12, lightClass: 'bg-[#5C7BA2]', darkClass: 'dark:bg-[#6A7F9A]' },
    { count: 13, lightClass: 'bg-[#567498]', darkClass: 'dark:bg-[#7A8FAA]' },
    { count: 999, lightClass: 'bg-[#567498]', darkClass: 'dark:bg-[#7A8FAA]' },
  ])(
    'maps count $count to color classes $lightClass / $darkClass',
    ({ count, lightClass, darkClass }) => {
      const { container } = render(
        <ContributionHeatmap
          contributionData={{ '2024-01-10': count }}
          startDate="2024-01-01"
          endDate="2024-01-31"
        />
      )

      const cell = container.querySelector('[data-date="2024-01-10"]') as HTMLElement
      expect(cell).toHaveAttribute('data-count', String(count))
      expect(cell).toHaveClass(lightClass, darkClass)
    }
  )

  it('displays and clears portal tooltip on hover, mouse leave, and scroll', () => {
    const { container } = render(<ContributionHeatmap {...defaultProps} unit="message" />)

    const cell = container.querySelector('[data-date="2024-01-01"]') as HTMLElement
    jest.spyOn(cell, 'getBoundingClientRect').mockReturnValue({
      left: 200,
      top: 230,
      right: 210,
      bottom: 240,
      width: 10,
      height: 10,
      x: 200,
      y: 230,
      toJSON: () => ({}),
    })
    fireEvent.mouseEnter(cell)

    const tooltip = screen.getByRole('status')
    expect(tooltip.parentElement).toBe(document.body)
    expect(tooltip).toHaveTextContent('Jan 1, 2024')
    expect(tooltip).toHaveTextContent('5 messages')

    const scroller = container.querySelector('.overflow-x-auto') as HTMLElement
    fireEvent.scroll(scroller)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()

    fireEvent.mouseEnter(cell)
    expect(screen.getByRole('status')).toBeInTheDocument()

    const calendarBox = container.querySelector('.contribution-heatmap .relative') as HTMLElement
    fireEvent.mouseLeave(calendarBox)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('renders tooltip in a fixed portal clamped within 375px mobile viewports', () => {
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 375 })
    const { container } = render(<ContributionHeatmap {...defaultProps} />)
    const root = container.querySelector('.contribution-heatmap') as HTMLElement

    const topCell = container.querySelector('[data-date="2024-01-01"]') as HTMLElement
    jest.spyOn(topCell, 'getBoundingClientRect').mockReturnValue({
      left: 20,
      top: 230,
      right: 30,
      bottom: 240,
      width: 10,
      height: 10,
      x: 20,
      y: 230,
      toJSON: () => ({}),
    })
    fireEvent.mouseEnter(topCell)

    const topTooltip = screen.getByRole('status')
    expect(root.contains(topTooltip)).toBe(false)
    expect(topTooltip.parentElement).toBe(document.body)
    expect(topTooltip.style.left).toBe('8px')
    expect(topTooltip.style.top).toBe('246px')
    expect(topTooltip.style.transform).toBe('')

    const lowerCell = container.querySelector('[data-date="2024-01-04"]') as HTMLElement
    jest.spyOn(lowerCell, 'getBoundingClientRect').mockReturnValue({
      left: 340,
      top: 270,
      right: 350,
      bottom: 280,
      width: 10,
      height: 10,
      x: 340,
      y: 270,
      toJSON: () => ({}),
    })
    fireEvent.mouseEnter(lowerCell)

    const lowerTooltip = screen.getByRole('status')
    expect(lowerTooltip.style.left).toBe('215px')
    expect(lowerTooltip.style.top).toBe('264px')
    expect(lowerTooltip.style.transform).toBe('translateY(-100%)')

    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1024 })
  })

  it('spans month headers across week columns for full-year calendars', () => {
    render(
      <ContributionHeatmap
        contributionData={{ '2024-01-15': 2 }}
        startDate="2024-01-01"
        endDate="2024-12-31"
      />
    )

    const janHeader = screen.getByText('Jan')
    expect(janHeader.style.gridColumn).toBe('1 / 5')
  })

  it.each([
    { variant: 'default' as const, minWidth: '600px', maxWidth: '839px' },
    { variant: 'medium' as const, minWidth: '500px', maxWidth: '746px' },
    { variant: 'compact' as const, minWidth: '400px', maxWidth: '653px' },
  ])(
    'applies dark mode color palette and $variant variant width bounds',
    ({ variant, minWidth, maxWidth }) => {
      mockUseTheme.mockReturnValue({
        theme: 'dark',
        setTheme: jest.fn(),
        themes: ['light', 'dark'],
        systemTheme: 'dark',
        resolvedTheme: 'dark',
      })

      const { container } = render(
        <ContributionHeatmap
          contributionData={{ '2024-01-15': 20 }}
          startDate="2024-01-01"
          endDate="2024-07-31"
          variant={variant}
        />
      )

      const highCell = container.querySelector('[data-date="2024-01-15"]') as HTMLElement
      expect(highCell).toHaveClass('bg-[#567498]', 'dark:bg-[#7A8FAA]')

      const chartBox = container.querySelector('.contribution-heatmap .relative') as HTMLElement
      expect(chartBox.style.minWidth).toBe(minWidth)
      expect(chartBox.style.maxWidth).toBe(maxWidth)
    }
  )

  it('shrinks short calendars below the variant minimum width', () => {
    const { container } = render(
      <ContributionHeatmap
        contributionData={{ '2024-01-03': 4 }}
        startDate="2024-01-01"
        endDate="2024-01-07"
        variant="default"
      />
    )

    const chartBox = container.querySelector('.contribution-heatmap .relative') as HTMLElement
    expect(chartBox.style.maxWidth).toBe('59px')
    expect(chartBox.style.minWidth).toBe('59px')
  })
})
