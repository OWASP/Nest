import { render, screen } from '@testing-library/react'
import { useTheme } from 'next-themes'
import React from 'react'
import { FaChartLine } from 'react-icons/fa'
import type { LineChartSeries } from 'types/healthMetrics'
import LineChart, { formatLineChartYAxis } from 'components/LineChart'

jest.mock('next-themes', () => ({
  useTheme: jest.fn(),
}))

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div style={{ width: 600, height: 200 }}>{children}</div>
    ),
    LineChart: ({
      data,
      children,
    }: {
      data?: Array<Record<string, unknown>>
      children: React.ReactNode
    }) => (
      <div data-testid="mock-chart" data-chart-data={JSON.stringify(data)}>
        {children}
      </div>
    ),
    CartesianGrid: () => null,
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
    Line: ({ dataKey }: { dataKey: string }) => <div data-testid={`line-${dataKey}`} />,
    Tooltip: ({
      contentStyle,
      formatter,
    }: {
      contentStyle?: React.CSSProperties
      formatter?: (value: unknown) => unknown
    }) => (
      <div
        data-testid="recharts-tooltip"
        data-bg={contentStyle?.backgroundColor ?? ''}
        data-color={contentStyle?.color ?? ''}
        data-formatted-tooltip={formatter ? String(formatter(64.156509)) : ''}
      />
    ),
    XAxis: ({
      interval,
      minTickGap,
      stroke,
    }: {
      interval?: number | string
      minTickGap?: number
      stroke?: string
    }) => (
      <div
        data-testid="recharts-xaxis"
        data-interval={interval ?? ''}
        data-min-tick-gap={minTickGap ?? ''}
        data-stroke={stroke ?? ''}
      />
    ),
    YAxis: ({
      allowDecimals,
      domain,
      stroke,
      tickFormatter,
    }: {
      allowDecimals?: boolean
      domain?: unknown
      stroke?: string
      tickFormatter?: (value: number) => string
    }) => (
      <div
        data-testid="recharts-yaxis"
        data-allow-decimals={String(allowDecimals)}
        data-domain={JSON.stringify(domain)}
        data-stroke={stroke ?? ''}
        data-formatted-sample={
          tickFormatter ? `${tickFormatter(1500)}|${tickFormatter(42.567)}` : ''
        }
      />
    ),
  }
})

jest.mock('components/AnchorTitle', () => {
  return jest.fn().mockImplementation(({ title }) => <div data-testid="anchor-title">{title}</div>)
})

jest.mock('components/SecondaryCard', () => {
  return jest.fn().mockImplementation(({ title, children }) => (
    <div data-testid="secondary-card">
      <div data-testid="card-title">{title}</div>
      <div data-testid="card-content">{children}</div>
    </div>
  ))
})

describe('LineChart', () => {
  const mockUseTheme = useTheme as jest.MockedFunction<typeof useTheme>

  const defaultProps = {
    title: 'Test Chart',
    series: [
      {
        name: 'Test Series',
        data: [10, 20, 30, 40, 50],
      },
    ] as LineChartSeries[],
  }

  beforeEach(() => {
    mockUseTheme.mockReturnValue({
      theme: 'light',
      setTheme: jest.fn(),
      resolvedTheme: 'light',
      themes: ['light', 'dark'],
      systemTheme: 'light',
    })
  })

  afterEach(() => {
    jest.clearAllMocks()
  })

  it('renders with title, light theme colors, and Y-axis formatting', () => {
    render(<LineChart {...defaultProps} icon={FaChartLine} />)

    expect(screen.getByTestId('secondary-card')).toBeInTheDocument()
    expect(screen.getByTestId('anchor-title')).toHaveTextContent('Test Chart')
    expect(screen.getByTestId('mock-chart')).toBeInTheDocument()
    expect(screen.getByTestId('line-Test Series')).toBeInTheDocument()
    expect(screen.queryByTestId('recharts-legend')).not.toBeInTheDocument()
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute('data-stroke', '#1E1E2C')
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute(
      'data-interval',
      'preserveStartEnd'
    )
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-stroke', '#1E1E2C')
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute(
      'data-formatted-sample',
      '1.5K|42.57'
    )
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-bg', '#FFFFFF')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-color', '#1E1E2C')
  })

  it('wires round prop to YAxis tickFormatter', () => {
    render(<LineChart {...defaultProps} round={true} />)

    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-formatted-sample', '1.5K|43')
  })

  it('transforms multi-series and labels into Recharts data rows with themed legend', () => {
    const testSeries: LineChartSeries[] = [
      { name: 'Series 1', data: [1, 2, 3] },
      { name: 'Series 2', data: [4, 5, 6] },
    ]
    const labels = ['Jan', 'Feb', 'Mar']

    render(<LineChart title="Multi" series={testSeries} labels={labels} />)

    const chart = screen.getByTestId('mock-chart')
    expect(JSON.parse(chart.dataset.chartData || '[]')).toEqual([
      { label: 'Jan', 'Series 1': 1, 'Series 2': 4 },
      { label: 'Feb', 'Series 1': 2, 'Series 2': 5 },
      { label: 'Mar', 'Series 1': 3, 'Series 2': 6 },
    ])
    const legend = screen.getByTestId('recharts-legend')
    expect(legend).toHaveAttribute('data-label-color', '#1E1E2C')
    expect(legend).toHaveAttribute('data-wrapper-color', '#1E1E2C')
  })

  it('configures XAxis overlap handling, YAxis auto domain/decimals, and Tooltip formatting', () => {
    const points = Array.from({ length: 20 }, (_, i) => i)

    const { rerender } = render(
      <LineChart title="Rounded" series={[{ name: 'S', data: points }]} round />
    )
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute(
      'data-interval',
      'preserveStartEnd'
    )
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute('data-min-tick-gap', '24')
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-domain', '["auto","auto"]')
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-allow-decimals', 'false')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-formatted-tooltip', '64')

    rerender(<LineChart title="Unrounded" series={[{ name: 'S', data: points }]} round={false} />)
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-allow-decimals', 'true')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute(
      'data-formatted-tooltip',
      '64.16'
    )
  })

  it('formats Y-axis values with K suffix and rounding', () => {
    expect(formatLineChartYAxis(1500)).toBe('1.5K')
    expect(formatLineChartYAxis(1000)).toBe('1.0K')
    expect(formatLineChartYAxis(42.567, false)).toBe('42.57')
    expect(formatLineChartYAxis(42.567, true)).toBe('43')
  })

  it('applies dark mode colors including resolved system theme', () => {
    mockUseTheme.mockReturnValue({
      theme: 'system',
      setTheme: jest.fn(),
      resolvedTheme: 'dark',
      themes: ['light', 'dark'],
      systemTheme: 'dark',
    })

    render(
      <LineChart
        title="Dark Multi"
        series={[
          { name: 'S1', data: [1, 2] },
          { name: 'S2', data: [3, 4] },
        ]}
      />
    )
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute('data-stroke', '#ECECEC')
    expect(screen.getByTestId('recharts-yaxis')).toHaveAttribute('data-stroke', '#ECECEC')
    expect(screen.getByTestId('recharts-legend')).toHaveAttribute('data-label-color', '#ECECEC')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-bg', '#1F2937')
    expect(screen.getByTestId('recharts-tooltip')).toHaveAttribute('data-color', '#ECECEC')
  })
})
