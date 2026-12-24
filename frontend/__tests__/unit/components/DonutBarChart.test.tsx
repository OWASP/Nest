import { render, screen } from '@testing-library/react'
import { useTheme } from 'next-themes'
import React from 'react'
import { FaChartBar, FaChartLine, FaChartPie } from 'react-icons/fa'
import DonutBarChart from 'components/DonutBarChart'

jest.mock('next-themes', () => ({
  useTheme: jest.fn(),
}))

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div style={{ width: 400, height: 250 }}>{children}</div>
    ),
    PieChart: ({
      accessibilityLayer,
      children,
    }: {
      accessibilityLayer?: boolean
      children: React.ReactNode
    }) => (
      <div
        data-testid="recharts-donut-chart"
        data-accessibility-layer={String(accessibilityLayer)}
      >
        {children}
      </div>
    ),
    Pie: ({
      data,
      label,
      rootTabIndex,
      children,
    }: {
      data?: Array<{ name: string; value: number; color: string }>
      label?: (props: {
        cx?: number
        cy?: number
        midAngle?: number
        innerRadius?: number
        outerRadius?: number
        percent?: number
      }) => React.ReactNode
      rootTabIndex?: number
      children?: React.ReactNode
    }) => {
      const total = data?.reduce((sum, entry) => sum + entry.value, 0) ?? 0
      const renderedLabels = data?.map((entry) =>
        typeof label === 'function' ? (
          <g key={entry.name}>
            {label({
              cx: 100,
              cy: 100,
              midAngle: 45,
              innerRadius: 42,
              outerRadius: 82,
              percent: total > 0 ? entry.value / total : 0,
            })}
          </g>
        ) : null
      )
      return (
        <div
          data-testid="recharts-pie"
          data-series={JSON.stringify(data)}
          data-root-tab-index={String(rootTabIndex)}
        >
          {data?.map((entry) => (
            <span key={entry.name}>{entry.name}</span>
          ))}
          <svg data-testid="recharts-pie-labels">{renderedLabels}</svg>
          {children}
        </div>
      )
    },
    Cell: ({ fill }: { fill?: string }) => (
      <div data-testid="recharts-cell" data-fill={fill ?? ''} />
    ),
    Legend: ({
      labelStyle,
      wrapperStyle,
    }: {
      labelStyle?: React.CSSProperties
      wrapperStyle?: React.CSSProperties
    }) => (
      <div
        data-testid="recharts-legend"
        data-label-color={labelStyle?.color ?? ''}
        data-wrapper-color={wrapperStyle?.color ?? ''}
      />
    ),
    Tooltip: ({ contentStyle }: { contentStyle?: React.CSSProperties }) => (
      <div
        data-testid="recharts-tooltip"
        data-bg={contentStyle?.backgroundColor ?? ''}
        data-color={contentStyle?.color ?? ''}
      />
    ),
  }
})

jest.mock('utils/round', () => ({
  round: jest.fn((value: number, decimals: number) => {
    return Math.round(value * Math.pow(10, decimals)) / Math.pow(10, decimals)
  }),
}))

jest.mock('components/AnchorTitle', () => {
  const MockAnchorTitle = ({ title }: { title: string }) => (
    <div data-testid="anchor-title">{title}</div>
  )
  MockAnchorTitle.displayName = 'AnchorTitle'
  return MockAnchorTitle
})

jest.mock('components/SecondaryCard', () => {
  const MockSecondaryCard = ({
    title,
    icon,
    children,
  }: {
    title: React.ReactNode
    icon?: { displayName?: string; name?: string }
    children: React.ReactNode
  }) => {
    const iconName = icon?.displayName ?? icon?.name ?? String(icon)

    return (
      <div data-testid="secondary-card" data-icon={iconName}>
        <div data-testid="card-title">{title}</div>
        <div data-testid="card-content">{children}</div>
      </div>
    )
  }
  MockSecondaryCard.displayName = 'SecondaryCard'
  return MockSecondaryCard
})

describe('DonutBarChart Component Test Suite', () => {
  const mockUseTheme = useTheme as jest.MockedFunction<typeof useTheme>

  beforeEach(() => {
    mockUseTheme.mockReturnValue({
      theme: 'light',
      setTheme: jest.fn(),
      themes: ['light', 'dark'],
      systemTheme: 'light',
      resolvedTheme: 'light',
    })
    jest.clearAllMocks()
  })

  it('renders the component with required props, percentage labels, and slice colors', () => {
    render(<DonutBarChart icon={FaChartPie} title="Test Chart" series={[50, 30, 20]} />)

    expect(screen.getByTestId('secondary-card')).toBeInTheDocument()
    expect(
      screen.getByLabelText(
        'Donut chart depicting health statuses: Healthy 50%, Need Attention 30%, Unhealthy 20%'
      )
    ).toBeInTheDocument()
    expect(screen.getByTestId('recharts-donut-chart')).toHaveAttribute(
      'data-accessibility-layer',
      'false'
    )
    expect(screen.getByTestId('recharts-pie')).toHaveAttribute('data-root-tab-index', '-1')
    expect(screen.getByText('Healthy')).toBeInTheDocument()
    expect(screen.getByText('Need Attention')).toBeInTheDocument()
    expect(screen.getByText('Unhealthy')).toBeInTheDocument()

    const pieLabels = Array.from(
      screen.getByTestId('recharts-pie-labels').querySelectorAll('text')
    ).map((el) => el.textContent)
    expect(pieLabels).toEqual(['50%', '30%', '20%'])

    const cells = screen.getAllByTestId('recharts-cell')
    expect(cells.map((cell) => cell.dataset.fill)).toEqual(['#0ef94e', '#f9b90e', '#f94e0e'])

    const legend = screen.getByTestId('recharts-legend')
    expect(legend).toHaveAttribute('data-label-color', '#1E1E2C')
    expect(legend).toHaveAttribute('data-wrapper-color', '#1E1E2C')

    const tooltip = screen.getByTestId('recharts-tooltip')
    expect(tooltip).toHaveAttribute('data-bg', '#FFFFFF')
    expect(tooltip).toHaveAttribute('data-color', '#1E1E2C')
  })

  it('renders title through AnchorTitle and passes icon to SecondaryCard', () => {
    render(<DonutBarChart icon={FaChartBar} title="Health Metrics" series={[60, 25, 15]} />)
    expect(screen.getByTestId('anchor-title')).toHaveTextContent('Health Metrics')

    render(<DonutBarChart icon={FaChartLine} title="System Status" series={[80, 15, 5]} />)
    expect(screen.getAllByTestId('secondary-card')[1]).toHaveAttribute('data-icon', 'FaChartLine')
  })

  it('processes series data with 1-decimal rounding and status colors', () => {
    render(
      <DonutBarChart icon={FaChartPie} title="Balanced Data" series={[33.333, 30.777, 43.668]} />
    )

    const pie = screen.getByTestId('recharts-pie')
    const parsed = JSON.parse(pie.dataset.series || '[]')
    expect(parsed).toEqual([
      { name: 'Healthy', value: 33.3, color: '#0ef94e' },
      { name: 'Need Attention', value: 30.8, color: '#f9b90e' },
      { name: 'Unhealthy', value: 43.7, color: '#f94e0e' },
    ])
  })

  it('handles empty series and extra series beyond the three named statuses', () => {
    const { rerender } = render(<DonutBarChart icon={FaChartPie} title="Empty" series={[]} />)
    expect(JSON.parse(screen.getByTestId('recharts-pie').dataset.series || '[]')).toEqual([])
    expect(screen.queryAllByTestId('recharts-cell')).toHaveLength(0)

    rerender(<DonutBarChart icon={FaChartPie} title="Extended" series={[40, 30, 20, 10]} />)
    const extended = JSON.parse(screen.getByTestId('recharts-pie').dataset.series || '[]')
    expect(extended).toEqual([
      { name: 'Healthy', value: 40, color: '#0ef94e' },
      { name: 'Need Attention', value: 30, color: '#f9b90e' },
      { name: 'Unhealthy', value: 20, color: '#f94e0e' },
      { name: 'Series 4', value: 10, color: '#0ef94e' },
    ])
    expect(screen.getAllByTestId('recharts-cell').map((c) => c.dataset.fill)).toEqual([
      '#0ef94e',
      '#f9b90e',
      '#f94e0e',
      '#0ef94e',
    ])
  })

  it('applies dark theme styling and skips zero percentage labels', () => {
    mockUseTheme.mockReturnValue({
      theme: 'system',
      setTheme: jest.fn(),
      themes: ['light', 'dark'],
      systemTheme: 'dark',
      resolvedTheme: 'dark',
    })

    render(<DonutBarChart icon={FaChartPie} title="Dark Chart" series={[0, 50, 50]} />)

    const pieLabels = Array.from(
      screen.getByTestId('recharts-pie-labels').querySelectorAll('text')
    ).map((el) => el.textContent)
    expect(pieLabels).toEqual(['50%', '50%'])
    expect(screen.getByTestId('recharts-legend')).toHaveAttribute('data-label-color', '#ececec')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-bg', '#1F2937')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-color', '#ececec')
  })
})
