import { render, screen } from '@testing-library/react'
import React from 'react'
import { FaFire } from 'react-icons/fa'
import '@testing-library/jest-dom'

interface MockBarDatum {
  name: string
  value: number
  requirement?: number
  fill: string
  labelText: string
}

let latestBarChartData: MockBarDatum[] = []

const getUniqueMockKeys = (items: MockBarDatum[]) => {
  const counts = new Map<string, number>()
  return items.map((item) => {
    const base = `${item.name}-${item.value}-${item.requirement ?? ''}`
    const n = (counts.get(base) ?? 0) + 1
    counts.set(base, n)
    return `${base}-${n}`
  })
}

jest.mock('recharts', () => {
  const actual = jest.requireActual('recharts')
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div data-testid="responsive-container" style={{ width: 600, height: 300 }}>
        {children}
      </div>
    ),
    ComposedChart: ({ data, children }: { data?: MockBarDatum[]; children: React.ReactNode }) => {
      latestBarChartData = data ?? []
      const keys = getUniqueMockKeys(latestBarChartData)
      return (
        <div data-testid="recharts-bar-chart" data-chart-data={JSON.stringify(data)}>
          {data?.map((item) => (
            <div key={keys.shift()} data-testid={`bar-row-${item.name}`} data-fill={item.fill}>
              <span>{item.name}</span>
              <span>{item.labelText}</span>
            </div>
          ))}
          {children}
        </div>
      )
    },
    Bar: ({ children }: { children?: React.ReactNode }) => {
      const cellKeys: Array<string | null> = []
      const childList = Array.isArray(children) ? children.flat() : [children]
      for (const child of childList) {
        if (React.isValidElement(child) && child.key !== null) {
          cellKeys.push(String(child.key))
        }
      }
      return (
        <div data-testid="recharts-bar" data-cell-keys={JSON.stringify(cellKeys)}>
          {children}
        </div>
      )
    },
    Cell: ({ fill }: { fill?: string }) => <div data-testid="recharts-cell" data-fill={fill} />,
    LabelList: ({
      dataKey,
      content,
    }: {
      dataKey?: string
      content?: (props: {
        x?: number
        y?: number
        width?: number
        height?: number
        value?: string
        index?: number
      }) => React.ReactNode
    }) => {
      const keys = getUniqueMockKeys(latestBarChartData)
      return (
        <svg data-testid="recharts-label-list" data-key={dataKey}>
          {latestBarChartData.map((item, index) => (
            <g key={keys.shift()}>
              {content?.({
                x: 0,
                y: 10 + index * 32,
                width: 100,
                height: 24,
                value: item.labelText,
                index,
              })}
            </g>
          ))}
        </svg>
      )
    },
    Scatter: ({
      dataKey,
      shape,
    }: {
      dataKey?: string
      shape?: (props: { cx?: number; cy?: number; payload?: MockBarDatum }) => React.ReactNode
    }) => {
      const keys = getUniqueMockKeys(latestBarChartData)
      return (
        <svg data-testid="recharts-scatter" data-key={dataKey}>
          {latestBarChartData.map((item) => (
            <g key={keys.shift()}>{shape?.({ cx: 100, cy: 40, payload: item })}</g>
          ))}
          {shape?.({})}
        </svg>
      )
    },
    Tooltip: ({
      content,
    }: {
      content?: (props: {
        active?: boolean
        payload?: Array<{ payload?: MockBarDatum }>
      }) => React.ReactNode
    }) => (
      <div data-testid="recharts-tooltip">
        {content?.({ active: false, payload: [] })}
        {content?.({ active: true, payload: [{ payload: undefined }] })}
        {latestBarChartData[0] &&
          content?.({ active: true, payload: [{ payload: latestBarChartData[0] }] })}
      </div>
    ),
    XAxis: ({ tickCount }: { tickCount?: number }) => (
      <div data-testid="recharts-xaxis" data-tick-count={tickCount ?? ''} />
    ),
    YAxis: ({
      width,
      tickFormatter,
    }: {
      width?: number
      tickFormatter?: (value: string) => string
    }) => (
      <div
        data-testid="recharts-yaxis"
        data-width={width ?? ''}
        data-formatted-labels={JSON.stringify(
          latestBarChartData.map((item) => (tickFormatter ? tickFormatter(item.name) : item.name))
        )}
      />
    ),
  }
})

const mockUseTheme = jest.fn()

jest.mock('next-themes', () => ({
  ThemeProvider: ({
    children,
    ...props
  }: {
    children: React.ReactNode
    [key: string]: unknown
  }) => <div {...props}>{children}</div>,
  useTheme: () => mockUseTheme(),
}))

jest.mock('components/AnchorTitle', () => {
  return function MockAnchorTitle({ title }: { title: string }) {
    return <div data-testid="anchor-title">{title}</div>
  }
})

jest.mock('components/SecondaryCard', () => {
  return function MockSecondaryCard({
    title,
    icon,
    children,
  }: {
    title: React.ReactNode
    icon?: unknown
    children: React.ReactNode
  }) {
    return (
      <div data-testid="secondary-card">
        <div data-testid="card-title">{title}</div>
        {icon && <div data-testid="card-icon">icon</div>}
        <div data-testid="card-content">{children}</div>
      </div>
    )
  }
})

import BarChart from 'components/BarChart'

const renderWithTheme = (ui: React.ReactElement, theme: 'light' | 'dark' = 'light') => {
  mockUseTheme.mockReturnValue({ theme, resolvedTheme: theme })
  return render(ui)
}

const mockProps = {
  title: 'Calories Burned',
  labels: ['Mon', 'Tue', 'Wed'],
  days: [200, 150, 100],
  requirements: [180, 170, 90],
}

describe('BarChart Component', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    latestBarChartData = []
    mockUseTheme.mockReturnValue({ theme: 'light', resolvedTheme: 'light' })
  })

  it('renders title, legend, series values, and requirement markers', () => {
    renderWithTheme(<BarChart {...mockProps} icon={FaFire} />)

    expect(screen.getByTestId('secondary-card')).toBeInTheDocument()
    expect(screen.getByTestId('anchor-title')).toHaveTextContent('Calories Burned')
    expect(screen.getByTestId('card-icon')).toBeInTheDocument()
    expect(screen.getByText('Actual')).toBeInTheDocument()
    expect(screen.getByText('Requirement')).toBeInTheDocument()
    expect(screen.getByTestId('bar-row-Mon')).toHaveTextContent('200 / 180')
    expect(screen.getByTestId('bar-row-Tue')).toHaveTextContent('150 / 170')
    expect(screen.getByTestId('bar-row-Wed')).toHaveTextContent('100 / 90')

    const chart = screen.getByTestId('recharts-bar-chart')
    expect(JSON.parse(chart.dataset.chartData || '[]')).toEqual([
      { name: 'Mon', value: 200, requirement: 180, fill: '#FF7875', labelText: '200 / 180' },
      { name: 'Tue', value: 150, requirement: 170, fill: '#FFBB33', labelText: '150 / 170' },
      { name: 'Wed', value: 100, requirement: 90, fill: '#FF7875', labelText: '100 / 90' },
    ])

    const cells = screen.getAllByTestId('recharts-cell')
    expect(cells.map((cell) => cell.getAttribute('data-fill'))).toEqual([
      '#FF7875',
      '#FFBB33',
      '#FF7875',
    ])
    expect(screen.getByTestId('recharts-label-list')).toHaveAttribute('data-key', 'labelText')

    const labelTexts = Array.from(
      screen.getByTestId('recharts-label-list').querySelectorAll('text')
    )
    expect(labelTexts.map((el) => el.textContent)).toEqual(['200 / 180', '150 / 170', '100 / 90'])
    expect(Number(labelTexts[0].getAttribute('x'))).toBeCloseTo(108)
    // Requirement 170 > value 150, so label clears marker at 100 * (170 / 150) + 8
    expect(Number(labelTexts[1].getAttribute('x'))).toBeCloseTo(100 * (170 / 150) + 8)
    expect(Number(labelTexts[2].getAttribute('x'))).toBeCloseTo(108)

    const scatter = screen.getByTestId('recharts-scatter')
    expect(scatter).toHaveAttribute('data-key', 'requirement')
    const markers = scatter.querySelectorAll('[data-testid="requirement-marker"]')
    expect(markers).toHaveLength(3)
    const markerLines = markers[0].querySelectorAll('line')
    expect(markerLines).toHaveLength(2)
    expect(markerLines[0]).toHaveAttribute('stroke', '#FFFFFF')
    expect(markerLines[0]).toHaveAttribute('y1', '25')
    expect(markerLines[0]).toHaveAttribute('y2', '55')
    expect(markerLines[1]).toHaveAttribute('stroke', '#FF7875')
    expect(markerLines[1]).toHaveAttribute('y1', '25')
    expect(markerLines[1]).toHaveAttribute('y2', '55')

    const tooltip = screen.getByTestId('recharts-tooltip')
    expect(tooltip).toHaveTextContent('Actual: 200')
    expect(tooltip).toHaveTextContent('Requirement: 180')
  })

  it('applies light mode threshold colors correctly', () => {
    renderWithTheme(
      <BarChart
        title="Thresholds"
        labels={['Under', 'Warning', 'Over']}
        days={[50, 80, 120]}
        requirements={[100, 100, 100]}
      />,
      'light'
    )

    expect(screen.getByTestId('bar-row-Under')).toHaveAttribute('data-fill', '#73D13D')
    expect(screen.getByTestId('bar-row-Warning')).toHaveAttribute('data-fill', '#FFBB33')
    expect(screen.getByTestId('bar-row-Over')).toHaveAttribute('data-fill', '#FF7875')
  })

  it('applies dark mode threshold colors and reverseColors correctly', () => {
    renderWithTheme(
      <BarChart
        title="Reverse Thresholds"
        labels={['Low', 'Mid', 'High']}
        days={[50, 80, 120]}
        requirements={[100, 100, 100]}
        reverseColors={[true, true, true]}
      />,
      'dark'
    )

    expect(screen.getByTestId('bar-row-Low')).toHaveAttribute('data-fill', '#FAAD14')
    expect(screen.getByTestId('bar-row-Mid')).toHaveAttribute('data-fill', '#FF4D4F')
    expect(screen.getByTestId('bar-row-High')).toHaveAttribute('data-fill', '#52C41A')
  })

  it('uses dark mode colors when the system theme resolves to dark', () => {
    mockUseTheme.mockReturnValue({ theme: 'system', resolvedTheme: 'dark' })

    render(
      <BarChart
        title="System Dark"
        labels={['Under', 'Over']}
        days={[50, 120]}
        requirements={[100, 100]}
      />
    )

    expect(screen.getByTestId('bar-row-Under')).toHaveAttribute('data-fill', '#52C41A')
    expect(screen.getByTestId('bar-row-Over')).toHaveAttribute('data-fill', '#FF4D4F')
    const cells = screen.getAllByTestId('recharts-cell')
    expect(cells.map((cell) => cell.getAttribute('data-fill'))).toEqual(['#52C41A', '#FF4D4F'])
    expect(screen.getByTestId('recharts-label-list')).toHaveAttribute('data-key', 'labelText')

    const scatter = screen.getByTestId('recharts-scatter')
    expect(scatter).toHaveAttribute('data-key', 'requirement')
    const markerLines = scatter.querySelectorAll('[data-testid="requirement-marker"] line')
    expect(markerLines[0]).toHaveAttribute('stroke', '#1F2937')
    expect(markerLines[1]).toHaveAttribute('stroke', '#FF4D4F')
  })

  it('omits requirement markers and treats missing requirements as green', () => {
    renderWithTheme(
      <BarChart
        title="No Requirements"
        labels={['Mon', 'Tue']}
        days={[50, 120]}
        requirements={[]}
      />
    )

    const chart = screen.getByTestId('recharts-bar-chart')
    expect(JSON.parse(chart.dataset.chartData || '[]')).toEqual([
      { name: 'Mon', value: 50, fill: '#73D13D', labelText: '50' },
      { name: 'Tue', value: 120, fill: '#73D13D', labelText: '120' },
    ])
    expect(screen.getByTestId('recharts-scatter').querySelectorAll('line')).toHaveLength(0)
    expect(screen.getByTestId('recharts-tooltip')).not.toHaveTextContent('Requirement:')
  })

  it('uses 4 X-axis ticks and compact Y-axis labels on mobile viewports', () => {
    ;(globalThis.matchMedia as jest.Mock).mockImplementation((query: string) => ({
      matches: query.includes('max-width'),
      media: query,
      onchange: null,
      addEventListener: jest.fn(),
      addListener: jest.fn(),
      dispatchEvent: jest.fn(),
      removeEventListener: jest.fn(),
      removeListener: jest.fn(),
    }))

    renderWithTheme(
      <BarChart
        title="Mobile Metrics"
        labels={[
          'Project Age',
          'Days Since Last Commit',
          'Days Since Last Release',
          'Days Since Last Pull Request',
          'Days Since OWASP Page Last Update',
        ]}
        days={[100, 10, 20, 30, 40]}
        requirements={[365, 30, 60, 45, 90]}
      />
    )
    expect(screen.getByTestId('recharts-xaxis')).toHaveAttribute('data-tick-count', '4')
    const yAxis = screen.getByTestId('recharts-yaxis')
    expect(yAxis).toHaveAttribute('data-width', '96')
    expect(JSON.parse(yAxis.dataset.formattedLabels || '[]')).toEqual([
      'Project Age',
      'Last Commit',
      'Last Release',
      'Last Pull…',
      'OWASP Page…',
    ])
  })

  it('handles empty data arrays without crashing', () => {
    renderWithTheme(<BarChart title="Empty" labels={[]} days={[]} requirements={[]} />)

    const chart = screen.getByTestId('recharts-bar-chart')
    expect(JSON.parse(chart.dataset.chartData || '[]')).toEqual([])
  })

  it('assigns unique cell keys when rows share identical labels, values, and requirements', () => {
    renderWithTheme(
      <BarChart
        title="Duplicates"
        labels={['Same', 'Same']}
        days={[10, 10]}
        requirements={[5, 5]}
      />
    )

    const bar = screen.getByTestId('recharts-bar')
    expect(JSON.parse(bar.dataset.cellKeys || '[]')).toEqual(['Same-10-5-1', 'Same-10-5-2'])
    expect(screen.getAllByTestId('bar-row-Same')).toHaveLength(2)
  })
})
