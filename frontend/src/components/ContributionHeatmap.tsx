'use client'

import React, { useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { buildContributionCalendar } from 'utils/contributionHeatmap'
import { formatCompactDateRange } from 'utils/dateFormatter'
import { pluralize } from 'utils/pluralize'

const MIN_WIDTH_BY_VARIANT = { compact: 400, medium: 500, default: 600 } as const
const MAX_HEIGHT_BY_VARIANT = { compact: 150, medium: 172, default: 195 } as const
const VISIBLE_WEEKDAYS = new Set(['Mon', 'Wed', 'Fri'])

interface ColorRange {
  from: number
  to: number
  className: string
  name: string
}

interface ActiveTooltip {
  date: string
  count: number
  left: number
  top: number
  placeAbove: boolean
}

/** Share activity thresholds and theme colors between calendar cells and the legend. */
const COLOR_RANGES: ColorRange[] = [
  { from: 0, to: 0, className: 'bg-[#E7E7E6] dark:bg-[#2C3A4D]', name: 'No activity' },
  { from: 1, to: 4, className: 'bg-[#7BA3C0] dark:bg-[#4A5F7A]', name: 'Low' },
  { from: 5, to: 8, className: 'bg-[#6C8EAB] dark:bg-[#5A6F8A]', name: 'Medium' },
  { from: 9, to: 12, className: 'bg-[#5C7BA2] dark:bg-[#6A7F9A]', name: 'High' },
  {
    from: 13,
    to: Number.MAX_SAFE_INTEGER,
    className: 'bg-[#567498] dark:bg-[#7A8FAA]',
    name: 'Very High',
  },
]

const getCellColorClass = (count: number): string => {
  const matched = COLOR_RANGES.find((range) => count >= range.from && count <= range.to)
  return matched?.className ?? COLOR_RANGES[0].className
}

/** Format zero activity, bounded activity bands, and the open-ended highest band. */
const formatRangeBounds = (from: number, to: number): string => {
  if (from === to) return `${from}`
  if (to === Number.MAX_SAFE_INTEGER) return `${from}+`
  return `${from}–${to}`
}

const formatCellDate = (date: string): string => {
  const parsedDate = new Date(`${date}T00:00:00Z`)
  return parsedDate.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

interface ContributionHeatmapProps {
  contributionData: Record<string, number>
  startDate: string
  endDate: string
  title?: string
  unit?: string
  variant?: 'default' | 'medium' | 'compact'
}

/** Display contribution or message activity within the supplied reporting period. */
const ContributionHeatmap: React.FC<ContributionHeatmapProps> = ({
  contributionData,
  startDate,
  endDate,
  title,
  unit = 'contribution',
  variant = 'default',
}) => {
  const [activeTooltip, setActiveTooltip] = useState<ActiveTooltip | null>(null)
  const [hoveredDate, setHoveredDate] = useState<string | null>(null)

  const showCellTooltip = (
    element: HTMLDivElement,
    rawDate: string,
    formattedDate: string,
    count: number,
    dayIndex: number
  ) => {
    const cellRect = element.getBoundingClientRect()
    const viewportWidth = typeof window !== 'undefined' ? window.innerWidth : 375
    const placeAbove = dayIndex >= 3 && cellRect.top > 72
    const left = Math.min(
      Math.max(8, cellRect.left + cellRect.width / 2 - 70),
      Math.max(8, viewportWidth - 160)
    )
    const top = placeAbove ? cellRect.top - 6 : cellRect.bottom + 6
    setHoveredDate(rawDate)
    setActiveTooltip({ date: formattedDate, count, left, top, placeAbove })
  }

  const clearTooltip = () => {
    setHoveredDate(null)
    setActiveTooltip(null)
  }

  const {
    heatmapSeries,
    weeksCount,
    monthLabels,
    startDate: calendarStart,
    endDate: calendarEnd,
  } = useMemo(
    () => buildContributionCalendar(startDate, endDate, contributionData, new Date()),
    [contributionData, startDate, endDate]
  )

  const { totalCount, activeDays } = useMemo(() => {
    let total = 0
    let active = 0
    for (const dayRow of heatmapSeries) {
      for (const cell of dayRow.data) {
        if (cell.y !== null) {
          total += cell.y
          if (cell.y > 0) active++
        }
      }
    }
    return { totalCount: total, activeDays: active }
  }, [heatmapSeries])

  const maxCellSize = Math.floor((MAX_HEIGHT_BY_VARIANT[variant] - 28) / 7)
  const maxChartWidth = Math.max(weeksCount, 1) * maxCellSize + Math.max(weeksCount - 1, 0) * 3 + 36
  const minChartWidth = Math.min(
    Math.max(MIN_WIDTH_BY_VARIANT[variant], weeksCount * 10 + 40),
    maxChartWidth
  )
  const weekColumns = useMemo(
    () => Array.from({ length: weeksCount }, (_, index) => `W${index + 1}`),
    [weeksCount]
  )
  const monthHeaders = useMemo(() => {
    const labeledIndices = weekColumns.reduce<number[]>((acc, weekLabel, index) => {
      if (monthLabels[weekLabel]) acc.push(index)
      return acc
    }, [])
    return labeledIndices.map((startIndex, position) => ({
      key: weekColumns[startIndex],
      label: monthLabels[weekColumns[startIndex]],
      startCol: startIndex + 1,
      endCol: (labeledIndices[position + 1] ?? weeksCount) + 1,
    }))
  }, [monthLabels, weekColumns, weeksCount])

  const summaryText = `${totalCount} ${pluralize(totalCount, unit)} across ${activeDays} active ${pluralize(activeDays, 'day')} (${formatCompactDateRange(calendarStart, calendarEnd)}).`

  return (
    <div className="contribution-heatmap relative w-full">
      {title && (
        <h3 className="mb-4 text-sm font-semibold text-gray-800 dark:text-gray-200">{title}</h3>
      )}

      <p className="sr-only">{summaryText}</p>

      <div className="w-full overflow-x-auto overflow-y-hidden pb-1" onScroll={clearTooltip}>
        <div
          className="relative"
          style={{ width: '100%', minWidth: minChartWidth, maxWidth: maxChartWidth }}
          onMouseLeave={clearTooltip}
        >
          {/* Month headers aligned with week columns */}
          <div className="mb-1 flex items-center" aria-hidden="true">
            <div className="w-9 shrink-0" />
            <div
              className="grid flex-1 gap-[3px] overflow-hidden text-[11px] text-gray-600 dark:text-gray-300"
              style={{ gridTemplateColumns: `repeat(${weeksCount}, minmax(0, 1fr))` }}
            >
              {monthHeaders.map(({ key, label, startCol, endCol }) => (
                <div
                  key={key}
                  className="min-w-0 truncate leading-none"
                  style={{ gridColumn: `${startCol} / ${endCol}`, gridRow: 1 }}
                >
                  {label}
                </div>
              ))}
            </div>
          </div>

          {/* Weekday labels + 7-row CSS grid */}
          <div className="flex items-stretch">
            <div
              className="grid w-9 shrink-0 grid-rows-7 gap-[3px] pr-2 text-right text-[11px] text-gray-600 dark:text-gray-300"
              aria-hidden="true"
            >
              {heatmapSeries.map((dayRow) => (
                <div key={dayRow.name} className="flex items-center justify-end leading-none">
                  {VISIBLE_WEEKDAYS.has(dayRow.name) ? dayRow.name : ''}
                </div>
              ))}
            </div>

            <div className="relative flex-1">
              <section
                className="grid grid-flow-col grid-rows-7 gap-[3px]"
                style={{ gridTemplateColumns: `repeat(${weeksCount}, minmax(0, 1fr))` }}
                aria-label={`${title ?? 'Activity'} calendar from ${calendarStart} to ${calendarEnd}`}
              >
                {weekColumns.map((weekLabel, weekIndex) =>
                  heatmapSeries.map((dayRow, dayIndex) => {
                    const cell = dayRow.data[weekIndex]
                    if (cell?.y == null) {
                      return (
                        <div
                          key={`${weekLabel}-${dayRow.name}`}
                          aria-hidden="true"
                          className="pointer-events-none invisible aspect-square w-full rounded-xs"
                        />
                      )
                    }

                    const formattedDate = formatCellDate(cell.date)
                    const countLabel = `${cell.y} ${pluralize(cell.y, unit)}`
                    const isHovered = hoveredDate === cell.date

                    return (
                      <div
                        key={cell.date}
                        data-date={cell.date}
                        data-count={cell.y}
                        className={`aspect-square w-full rounded-xs transition-transform ${getCellColorClass(
                          cell.y
                        )} ${isHovered ? 'scale-110 ring-1 ring-gray-500 dark:ring-gray-300' : ''}`}
                        onMouseEnter={(e) =>
                          showCellTooltip(
                            e.currentTarget,
                            cell.date,
                            formattedDate,
                            cell.y as number,
                            dayIndex
                          )
                        }
                      >
                        <span className="sr-only">{`${formattedDate}: ${countLabel}`}</span>
                      </div>
                    )
                  })
                )}
              </section>
            </div>
          </div>
        </div>
      </div>

      {activeTooltip &&
        typeof document !== 'undefined' &&
        createPortal(
          <output
            className="pointer-events-none fixed z-50 rounded-lg border border-gray-200 bg-white px-3.5 py-2.5 text-xs whitespace-nowrap shadow-lg dark:border-gray-700 dark:bg-gray-800"
            style={{
              left: activeTooltip.left,
              top: activeTooltip.top,
              transform: activeTooltip.placeAbove ? 'translateY(-100%)' : undefined,
            }}
          >
            <span className="mb-1 block text-sm font-semibold text-gray-900 dark:text-gray-100">
              {activeTooltip.date}
            </span>
            <span className="block text-gray-500 dark:text-gray-400">
              {activeTooltip.count} {pluralize(activeTooltip.count, unit)}
            </span>
          </output>,
          document.body
        )}

      <div className="mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 pb-2 text-xs text-gray-600 dark:text-gray-300">
        <p>
          <span className="sr-only">Displayed period: </span>
          <span>{formatCompactDateRange(calendarStart, calendarEnd)}</span>
        </p>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          <span aria-hidden="true">Less</span>
          <ul aria-label={`Daily ${unit} counts, from less to more`} className="flex gap-1">
            {COLOR_RANGES.map(({ from, to, className, name }) => {
              const description = `${formatRangeBounds(from, to)} ${pluralize(to, unit)} per day`
              return (
                <li key={name} title={description}>
                  <span aria-hidden="true" className={`block h-3 w-3 rounded-xs ${className}`} />
                  <span className="sr-only">{description}</span>
                </li>
              )
            })}
          </ul>
          <span aria-hidden="true">More</span>
        </div>
      </div>
    </div>
  )
}

export default ContributionHeatmap
