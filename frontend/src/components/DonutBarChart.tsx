'use client'

import { useTheme } from 'next-themes'
import React, { useEffect, useState } from 'react'
import type { IconType } from 'react-icons'
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { round } from 'utils/round'
import AnchorTitle from 'components/AnchorTitle'
import SecondaryCard from 'components/SecondaryCard'

const STATUS_LABELS = ['Healthy', 'Need Attention', 'Unhealthy'] as const
const STATUS_COLORS = ['#0ef94e', '#f9b90e', '#f94e0e'] as const
const RADIAN = Math.PI / 180

interface DonutLabelProps {
  cx?: number
  cy?: number
  midAngle?: number
  innerRadius?: number
  outerRadius?: number
  percent?: number
}

const renderInsideLabel = ({
  cx = 0,
  cy = 0,
  midAngle = 0,
  innerRadius = 0,
  outerRadius = 0,
  percent = 0,
}: DonutLabelProps) => {
  if (percent < 0.05) {
    return null
  }
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5
  const x = cx + radius * Math.cos(-midAngle * RADIAN)
  const y = cy + radius * Math.sin(-midAngle * RADIAN)

  return (
    <text
      x={x}
      y={y}
      fill="#FFFFFF"
      stroke="#111827"
      strokeWidth={2.5}
      paintOrder="stroke"
      fontSize={12}
      fontWeight={600}
      textAnchor="middle"
      dominantBaseline="central"
    >
      {`${round(percent * 100, 1)}%`}
    </text>
  )
}

const DonutBarChart: React.FC<{
  icon: IconType
  title: string
  series: number[]
}> = ({ icon, title, series }) => {
  const [mounted, setMounted] = useState(false)
  const { theme, resolvedTheme } = useTheme()

  useEffect(() => {
    setMounted(true)
  }, [])

  const isDarkMode = mounted && (resolvedTheme ?? theme) === 'dark'
  const textColor = isDarkMode ? '#ececec' : '#1E1E2C'

  const chartData = series.map((value, index) => ({
    name: STATUS_LABELS[index] ?? `Series ${index + 1}`,
    value: round(value, 1),
    color: STATUS_COLORS[index % STATUS_COLORS.length],
  }))

  const total = chartData.reduce((sum, entry) => sum + entry.value, 0)
  const statusSummary =
    total > 0
      ? chartData
          .map((entry) => `${entry.name} ${round((entry.value / total) * 100, 1)}%`)
          .join(', ')
      : ''
  const ariaLabel = statusSummary
    ? `Donut chart depicting health statuses: ${statusSummary}`
    : 'Donut chart depicting health statuses'

  return (
    <SecondaryCard title={<AnchorTitle title={title} />} icon={icon}>
      <div role="img" aria-label={ariaLabel} style={{ width: '100%', height: 250 }}>
        {mounted && (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart accessibilityLayer={false}>
              <Pie
                data={chartData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="45%"
                innerRadius="42%"
                outerRadius="82%"
                rootTabIndex={-1}
                stroke="none"
                labelLine={false}
                label={renderInsideLabel}
              >
                {chartData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  backgroundColor: isDarkMode ? '#1F2937' : '#FFFFFF',
                  borderColor: isDarkMode ? '#374151' : '#E5E7EB',
                  borderRadius: 8,
                  color: textColor,
                }}
              />
              <Legend
                verticalAlign="bottom"
                labelStyle={{ color: textColor }}
                wrapperStyle={{ color: textColor, fontSize: 12 }}
              />
            </PieChart>
          </ResponsiveContainer>
        )}
      </div>
    </SecondaryCard>
  )
}

export default DonutBarChart
