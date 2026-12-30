'use client'

import { useTheme } from 'next-themes'
import React, { useEffect, useMemo, useState } from 'react'
import type { IconType } from 'react-icons'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart as RechartsLineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { LineChartSeries } from 'types/healthMetrics'
import AnchorTitle from 'components/AnchorTitle'
import SecondaryCard from 'components/SecondaryCard'

const LINE_COLORS = ['#008FFB', '#00E396', '#FEB019', '#FF4560', '#775DD0']

export const formatLineChartYAxis = (value: number, round?: boolean): string => {
  if (value >= 1000) {
    return `${(value / 1000).toFixed(1)}K`
  }
  return `${value.toFixed(round ? 0 : 2)}`
}

const LineChart: React.FC<{
  title: string
  series: LineChartSeries[]
  labels?: string[]
  icon?: IconType
  round?: boolean
}> = ({ title, series, labels, icon, round }) => {
  const [mounted, setMounted] = useState(false)
  const { theme, resolvedTheme } = useTheme()

  useEffect(() => {
    setMounted(true)
  }, [])

  const isDarkMode = mounted && (resolvedTheme ?? theme) === 'dark'
  const color = isDarkMode ? '#ECECEC' : '#1E1E2C'

  const chartData = useMemo(() => {
    const pointCount = Math.max(labels?.length ?? 0, ...series.map((item) => item.data.length), 0)

    return Array.from({ length: pointCount }, (_, index) => {
      const point: Record<string, string | number | undefined> = {
        label: labels?.[index] ?? String(index + 1),
      }
      for (const item of series) {
        point[item.name] = item.data[index]
      }
      return point
    })
  }, [labels, series])

  return (
    <SecondaryCard title={<AnchorTitle title={title} />} icon={icon}>
      <div className="w-full" style={{ height: 200 }}>
        {mounted && (
          <ResponsiveContainer width="100%" height="100%">
            <RechartsLineChart
              accessibilityLayer
              data={chartData}
              margin={{ top: 8, right: 16, bottom: 4, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
              <XAxis
                dataKey="label"
                interval="preserveStartEnd"
                minTickGap={24}
                stroke={color}
                tick={{ fill: color, fontSize: 12 }}
              />
              <YAxis
                domain={['auto', 'auto']}
                allowDecimals={!round}
                stroke={color}
                tick={{ fill: color, fontSize: 12 }}
                tickFormatter={(value: number) => formatLineChartYAxis(value, round)}
              />
              <Tooltip
                formatter={(value) =>
                  typeof value === 'number' ? formatLineChartYAxis(value, round) : value
                }
                contentStyle={{
                  backgroundColor: isDarkMode ? '#1F2937' : '#FFFFFF',
                  borderColor: isDarkMode ? '#374151' : '#E5E7EB',
                  borderRadius: 8,
                  color,
                }}
              />
              {series.length > 1 && (
                <Legend labelStyle={{ color }} wrapperStyle={{ fontSize: 12, color }} />
              )}
              {series.map((item, index) => (
                <Line
                  key={item.name}
                  type="monotone"
                  dataKey={item.name}
                  stroke={LINE_COLORS[index % LINE_COLORS.length]}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4 }}
                />
              ))}
            </RechartsLineChart>
          </ResponsiveContainer>
        )}
      </div>
    </SecondaryCard>
  )
}

export default LineChart
