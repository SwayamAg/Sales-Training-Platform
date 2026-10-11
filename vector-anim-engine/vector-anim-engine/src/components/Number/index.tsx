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
    const w = 300, h = 200
    return (
      <g>
        <rect x={-w/2} y={-h/2} width={w} height={h} rx={theme.radius} fill={theme.colors.cardBg || theme.colors.surface} stroke={theme.colors.border} strokeWidth={1} />
        <rect x={-w/2} y={-h/2} width={w} height={4} rx={2} fill={theme.colors.primary} fillOpacity={0.6} />
        <text y={-40} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font} fontWeight={500}>{el.label}</text>
        <text y={30} textAnchor="middle" fill={theme.colors.text} fontSize={56} fontFamily={font} fontWeight={700}>
          <tspan fill={theme.colors.accent} fontSize={38}>{prefix}</tspan>{formatted}<tspan fill={theme.colors.accent} fontSize={38}>{suffix}</tspan>
        </text>
        {el.sublabel && <text y={60} textAnchor="middle" fill={theme.colors.mutedText} fontSize={16} fontFamily={font}>{el.sublabel}</text>}
      </g>
    )
  }

  const el = element as NumberElement
  return (
    <g>
      <text y={10} textAnchor="middle" fill={theme.colors.text} fontSize={64} fontFamily={font} fontWeight={700}>
        <tspan fill={theme.colors.accent} fontSize={44}>{prefix}</tspan>{formatted}<tspan fill={theme.colors.accent} fontSize={44}>{suffix}</tspan>
      </text>
      {el.label && <text y={50} textAnchor="middle" fill={theme.colors.mutedText} fontSize={20} fontFamily={font}>{el.label}</text>}
    </g>
  )
}
