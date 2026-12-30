'use client'

import { useIsMobile } from 'hooks/useIsMobile'
import { useTheme } from 'next-themes'
import React, { useEffect, useState } from 'react'
import type { IconType } from 'react-icons'
import {
  Bar,
  Cell,
  ComposedChart,
  LabelList,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import AnchorTitle from 'components/AnchorTitle'
import SecondaryCard from 'components/SecondaryCard'

interface BarChartDatum {
  name: string
  value: number
  requirement?: number
  fill: string
  labelText: string
}

interface RequirementMarkerProps {
  cx?: number
  cy?: number
  strokeColor: string
  outlineColor: string
}

const RequirementMarker: React.FC<RequirementMarkerProps> = ({
  cx,
  cy,
  strokeColor,
  outlineColor,
}) => {
  if (typeof cx !== 'number' || typeof cy !== 'number') {
    return null
  }

  return (
    <g data-testid="requirement-marker">
      <line
        x1={cx}
        x2={cx}
        y1={cy - 15}
        y2={cy + 15}
        stroke={outlineColor}
        strokeWidth={6}
        strokeLinecap="round"
      />
      <line
        x1={cx}
        x2={cx}
        y1={cy - 15}
        y2={cy + 15}
        stroke={strokeColor}
        strokeWidth={4}
        strokeLinecap="round"
      />
    </g>
  )
}

const MAX_MOBILE_LABEL_LENGTH = 15

const formatMobileAxisLabel = (label: string): string => {
  const compact = label.replace(/^Days Since /, '')
  if (compact.length <= MAX_MOBILE_LABEL_LENGTH) {
    return compact
  }
  const sliced = compact.slice(0, MAX_MOBILE_LABEL_LENGTH - 1)
  const lastSpace = sliced.lastIndexOf(' ')
  const truncated = lastSpace > 0 ? sliced.slice(0, lastSpace) : sliced
  return `${truncated.trimEnd()}…`
}

interface BarChartTooltipProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: BarChartDatum }>
  isDarkMode: boolean
  themeColor: string
}

const BarChartTooltip: React.FC<BarChartTooltipProps> = ({
  active,
  payload,
  isDarkMode,
  themeColor,
}) => {
  if (!active || !payload?.length) {
    return null
  }
  const item = payload[0]?.payload
  if (!item) {
    return null
  }
  return (
    <div
      className="rounded-lg border px-3 py-2 text-xs shadow-md"
      style={{
        backgroundColor: isDarkMode ? '#1F2937' : '#FFFFFF',
        borderColor: isDarkMode ? '#374151' : '#E5E7EB',
        color: themeColor,
      }}
    >
      <div className="mb-1 font-semibold">{item.name}</div>
      <div>Actual: {item.value}</div>
      {item.requirement !== undefined && <div>Requirement: {item.requirement}</div>}
    </div>
  )
}

const createTooltipRenderer = (isDarkMode: boolean, themeColor: string) =>
  function renderTooltip({
    active,
    payload,
  }: {
    active?: boolean
    payload?: ReadonlyArray<{ payload?: BarChartDatum }>
  }) {
    return (
      <BarChartTooltip
        active={active}
        payload={payload}
        isDarkMode={isDarkMode}
        themeColor={themeColor}
      />
    )
  }

const createRequirementMarkerRenderer = (strokeColor: string, outlineColor: string) =>
  function renderRequirementMarker(props: unknown) {
    const { cx, cy, payload } = (props ?? {}) as {
      cx?: number
      cy?: number
      payload?: BarChartDatum
    }
    const hasRequirement = !payload || payload.requirement !== undefined
    return (
      <RequirementMarker
        cx={hasRequirement ? cx : undefined}
        cy={cy}
        strokeColor={strokeColor}
        outlineColor={outlineColor}
      />
    )
  }

const renderBarCells = (data: BarChartDatum[]) => {
  const seenKeys = new Map<string, number>()
  return data.map((entry) => {
    const baseKey = `${entry.name}-${entry.value}-${entry.requirement ?? ''}`
    const occurrence = (seenKeys.get(baseKey) ?? 0) + 1
    seenKeys.set(baseKey, occurrence)
    return <Cell key={`${baseKey}-${occurrence}`} fill={entry.fill} />
  })
}

interface BarLabelProps {
  x?: number | string
  y?: number | string
  width?: number | string
  height?: number | string
  value?: string | number | boolean | null
  index?: number
}

const createBarLabelRenderer = (data: BarChartDatum[], fill: string, fontSize: number) =>
  function renderBarLabel(props: BarLabelProps) {
    const x = Number(props.x ?? 0)
    const y = Number(props.y ?? 0)
    const width = Number(props.width ?? 0)
    const height = Number(props.height ?? 0)
    const datum = props.index !== undefined ? data[props.index] : undefined

    let labelX = x + width + 8
    if (datum?.requirement !== undefined && datum.value > 0 && width > 0) {
      const markerX = x + width * (datum.requirement / datum.value)
      labelX = Math.max(x + width, markerX) + 8
    }

    return (
      <text
        x={labelX}
        y={y + height / 2}
        fill={fill}
        fontSize={fontSize}
        textAnchor="start"
        dominantBaseline="central"
      >
        {props.value}
      </text>
    )
  }

const BarChart: React.FC<{
  title: string
  icon?: IconType
  labels: string[]
  days: number[]
  requirements: number[]
  reverseColors?: boolean[]
}> = ({ title, days, icon, requirements, labels, reverseColors }) => {
  const [mounted, setMounted] = useState(false)
  const isMobile = useIsMobile()
  const { theme, resolvedTheme } = useTheme()

  useEffect(() => {
    setMounted(true)
  }, [])

  const isDarkMode = mounted && (resolvedTheme ?? theme) === 'dark'

  const themeColor = isDarkMode ? '#ECECEC' : '#1E1E2C'
  const markerOutlineColor = isDarkMode ? '#1F2937' : '#FFFFFF'
  const redColor = isDarkMode ? '#FF4D4F' : '#FF7875'
  const greenColor = isDarkMode ? '#52C41A' : '#73D13D'
  const orangeColor = isDarkMode ? '#FAAD14' : '#FFBB33'

  const getBarColor = (
    value: number,
    requirement: number | undefined,
    isReversed?: boolean
  ): string => {
    if (requirement === undefined) {
      return greenColor
    }
    if (isReversed) {
      if (value < requirement * 0.75) {
        return orangeColor
      }
      if (value < requirement) {
        return redColor
      }
      return greenColor
    }

    if (value > requirement) {
      return redColor
    }
    if (value > requirement * 0.75) {
      return orangeColor
    }
    return greenColor
  }

  const data: BarChartDatum[] = days.map((day, index) => {
    const requirement = requirements[index]
    const labelText = requirement !== undefined ? `${day} / ${requirement}` : String(day)

    return {
      name: labels[index] ?? '',
      value: day,
      requirement,
      fill: getBarColor(day, requirement, reverseColors?.[index]),
      labelText,
    }
  })

  return (
    <SecondaryCard title={<AnchorTitle title={title} />} icon={icon}>
      <div className="w-full" style={{ height: 300 }}>
        {mounted && (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              accessibilityLayer
              data={data}
              layout="vertical"
              margin={
                isMobile
                  ? { top: 12, right: 64, bottom: 8, left: 4 }
                  : { top: 12, right: 72, bottom: 8, left: 16 }
              }
            >
              <XAxis
                type="number"
                tickCount={isMobile ? 4 : undefined}
                stroke={themeColor}
                tick={{ fill: themeColor, fontSize: isMobile ? 11 : 12 }}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={isMobile ? 96 : 140}
                tickFormatter={isMobile ? formatMobileAxisLabel : undefined}
                stroke={themeColor}
                tick={{ fill: themeColor, fontSize: isMobile ? 11 : 12 }}
              />
              <Tooltip cursor={false} content={createTooltipRenderer(isDarkMode, themeColor)} />
              <Bar dataKey="value" name="Actual" barSize={24} radius={[0, 4, 4, 0]}>
                {renderBarCells(data)}
                <LabelList
                  dataKey="labelText"
                  content={createBarLabelRenderer(data, themeColor, isMobile ? 11 : 12)}
                />
              </Bar>
              <Scatter
                dataKey="requirement"
                name="Requirement"
                fill={redColor}
                shape={createRequirementMarkerRenderer(redColor, markerOutlineColor)}
              />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
      <div className="mt-2 flex items-center justify-center gap-6 text-xs text-[#1E1E2C] dark:text-[#ECECEC]">
        <span className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block h-3 w-3 rounded-full"
            style={{ backgroundColor: greenColor }}
          />
          <span>Actual</span>
        </span>
        <span className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block h-3 w-1 rounded-full"
            style={{ backgroundColor: redColor }}
          />
          <span>Requirement</span>
        </span>
      </div>
    </SecondaryCard>
  )
}

export default BarChart
