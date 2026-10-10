import React from 'react'
import type { Theme, ChartData } from '../../schemas'

const COLORS = ['#4F8CFF', '#56D6A0', '#FFC857', '#FF6B6B', '#A78BFA', '#F472B6']

type ChartElement = { type: 'chart'; chartType: 'bar' | 'line' | 'donut' | 'progress' | 'comparison'; data: ChartData; width?: number; height?: number; title?: string }
type Props = { element: ChartElement; animationProgress: number; theme: Theme }

function getPoints(data: ChartData): Array<{ label: string; value: number; color?: string }> {
  if (!data.datasets[0]) return []
  return data.datasets[0].data.map((d: any) => typeof d === 'number' ? { label: '', value: d } : d)
}

export const ChartComponent: React.FC<Props> = ({ element, animationProgress, theme }) => {
  const w = element.width ?? 600
  const h = element.height ?? 400
  const points = getPoints(element.data)
  const font = theme.typography.body

  if (element.chartType === 'bar') {
    const maxVal = Math.max(...points.map(p => p.value), 1)
    const barW = (w - 80) / (points.length * 1.5 + 0.5)
    const chartH = h - 80
    return (
      <g transform={`translate(${-w/2}, ${-h/2})`}>
        {element.title && <text x={w/2} y={28} textAnchor="middle" fill={theme.colors.text} fontSize={20} fontFamily={font} fontWeight={600}>{element.title}</text>}
        {[0,1,2,3,4].map(i => (
          <line key={i} x1={50} y1={40 + chartH * i / 4} x2={w - 10} y2={40 + chartH * i / 4}
            stroke={theme.colors.border} strokeWidth={1} opacity={0.4} />
        ))}
        {points.map((pt, i) => {
          const x = 60 + i * (w - 70) / points.length + (w - 70) / points.length / 2 - barW / 2
          const barHeight = (pt.value / maxVal) * chartH * animationProgress
          const y = 40 + chartH - barHeight
          const color = pt.color ?? COLORS[i % COLORS.length]
          return (
            <g key={i}>
              <rect x={x} y={y} width={barW} height={barHeight} rx={4} fill={color} />
              {animationProgress > 0.7 && <text x={x + barW/2} y={y - 6} textAnchor="middle" fill={theme.colors.text} fontSize={14} fontFamily={font}>{pt.label || pt.value}</text>}
              <text x={x + barW/2} y={h - 14} textAnchor="middle" fill={theme.colors.mutedText} fontSize={14} fontFamily={font}>{pt.label}</text>
            </g>
          )
        })}
      </g>
    )
  }

  if (element.chartType === 'donut') {
    const total = points.reduce((s, p) => s + p.value, 0) || 1
    const r = Math.min(w, h) / 2 - 40
    const innerR = r * 0.6
    let startAngle = -Math.PI / 2
    return (
      <g>
        {points.map((pt, i) => {
          const slice = (pt.value / total) * 2 * Math.PI * animationProgress
          const endAngle = startAngle + slice
          const x1 = r * Math.cos(startAngle), y1 = r * Math.sin(startAngle)
          const x2 = r * Math.cos(endAngle), y2 = r * Math.sin(endAngle)
          const ix1 = innerR * Math.cos(startAngle), iy1 = innerR * Math.sin(startAngle)
          const ix2 = innerR * Math.cos(endAngle), iy2 = innerR * Math.sin(endAngle)
          const large = slice > Math.PI ? 1 : 0
          const color = pt.color ?? COLORS[i % COLORS.length]
          const result = (
            <path key={i} d={`M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${ix2} ${iy2} A ${innerR} ${innerR} 0 ${large} 0 ${ix1} ${iy1} Z`} fill={color} />
          )
          startAngle = endAngle
          return result
        })}
        {element.title && <text y={8} textAnchor="middle" fill={theme.colors.text} fontSize={20} fontFamily={font} fontWeight={600}>{element.title}</text>}
      </g>
    )
  }

  if (element.chartType === 'progress') {
    const ds = element.data.datasets[0]
    const val: number = typeof ds?.data[0] === 'number' ? ds.data[0] as number : ((ds?.data[0] as any)?.value ?? 0)
    const pct = (val / 100) * animationProgress
    const barH = 40
    return (
      <g>
        <rect x={-w/2} y={-barH/2} width={w} height={barH} rx={barH/2} fill={theme.colors.surface} />
        <rect x={-w/2} y={-barH/2} width={w * pct} height={barH} rx={barH/2} fill={ds?.color ?? theme.colors.primary} />
        {element.title && <text y={barH} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font}>{element.title}</text>}
      </g>
    )
  }

  return (
    <g>
      <rect x={-w/2} y={-h/2} width={w} height={h} rx={8} fill={theme.colors.surface} />
      <text textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font}>Chart: {element.chartType}</text>
    </g>
  )
}
