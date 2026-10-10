import React from 'react'
import type { Theme } from '../../schemas'

export function formatNumber(value: number, format?: string): string {
  if (format === 'lakh') return `${(value / 100000).toFixed(value % 100000 === 0 ? 0 : 1)}L`
  if (format === 'crore') return `${(value / 10000000).toFixed(value % 10000000 === 0 ? 0 : 1)}Cr`
  if (format === 'percent') return `${value}%`
  return Math.round(value).toLocaleString('en-IN')
}

type NumberElement = { type: 'number'; value: number; prefix?: string; suffix?: string; label?: string; format?: string }
type MetricElement = { type: 'metric'; value: number; prefix?: string; suffix?: string; label: string; sublabel?: string }
type Props = { element: NumberElement | MetricElement; currentValue: number; theme: Theme }

export const NumberComponent: React.FC<Props> = ({ element, currentValue, theme }) => {
  const formatted = formatNumber(Math.round(currentValue), (element as any).format)
  const prefix = element.prefix ?? ''
  const suffix = element.suffix ?? ''
  const font = theme.typography.number
  if (element.type === 'metric') {
    const el = element as MetricElement
    return (
      <g>
        <text y={-60} textAnchor="middle" fill={theme.colors.mutedText} fontSize={22} fontFamily={font} fontWeight={500}>{el.label}</text>
        <text y={20} textAnchor="middle" fill={theme.colors.text} fontSize={72} fontFamily={font} fontWeight={700}>
          <tspan fill={theme.colors.accent} fontSize={50}>{prefix}</tspan>{formatted}<tspan fill={theme.colors.accent} fontSize={50}>{suffix}</tspan>
        </text>
        {el.sublabel && <text y={55} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font}>{el.sublabel}</text>}
      </g>
    )
  }
  const el = element as NumberElement
  return (
    <g>
      <text y={10} textAnchor="middle" fill={theme.colors.text} fontSize={80} fontFamily={font} fontWeight={700}>
        <tspan fill={theme.colors.accent} fontSize={56}>{prefix}</tspan>{formatted}<tspan fill={theme.colors.accent} fontSize={56}>{suffix}</tspan>
      </text>
      {el.label && <text y={60} textAnchor="middle" fill={theme.colors.mutedText} fontSize={22} fontFamily={font}>{el.label}</text>}
    </g>
  )
}
