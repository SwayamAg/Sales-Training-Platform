import React from 'react'
import type { Theme, ChartData } from '../../schemas'

const COLORS = ['#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899']

type ChartElement = {
  type: 'chart'
  chartType: 'bar' | 'line' | 'donut' | 'progress' | 'comparison'
  data: ChartData
  width?: number
  height?: number
  title?: string
}
type Props = { element: ChartElement; animationProgress: number; theme: Theme }

function getPoints(data: ChartData): Array<{ label: string; value: number; color?: string }> {
  if (!data.datasets || !data.datasets[0]) return []
  return data.datasets[0].data.map((d: any) => (typeof d === 'number' ? { label: '', value: d } : d))
}

export const ChartComponent: React.FC<Props> = ({ element, animationProgress, theme }) => {
  const w = element.width ?? 580
  const h = element.height ?? 380
  const points = getPoints(element.data)
  const font = theme.typography.body

  if (element.chartType === 'bar') {
    const maxVal = Math.max(...points.map((p) => p.value), 1)
    const paddingLeft = 60
    const paddingRight = 40
    const paddingTop = 70
    const paddingBottom = 60
    const chartW = w - paddingLeft - paddingRight
    const chartH = h - paddingTop - paddingBottom
    const barW = Math.min(80, chartW / (points.length * 1.6 + 0.4))

    return (
      <g transform={`translate(${-w / 2}, ${-h / 2})`}>
        {/* Card Container Backing */}
        <rect
          x={0}
          y={0}
          width={w}
          height={h}
          rx={theme.radius || 16}
          fill={theme.colors.cardBg || theme.colors.surface}
          stroke={theme.colors.border}
          strokeWidth={1}
          filter="url(#layer-shadow-3)"
        />
        {/* Decorative Top Accent Bar */}
        <rect x={0} y={0} width={w} height={5} rx={2.5} fill={theme.colors.primary} fillOpacity={0.7} />

        {/* Card Title */}
        {element.title && (
          <text
            x={w / 2}
            y={36}
            textAnchor="middle"
            fill={theme.colors.text}
            fontSize={22}
            fontFamily={theme.typography.heading}
            fontWeight={700}
          >
            {element.title}
          </text>
        )}

        {/* Grid lines */}
        {[0, 1, 2, 3].map((i) => {
          const gy = paddingTop + (chartH * i) / 3
          return (
            <line
              key={i}
              x1={paddingLeft}
              y1={gy}
              x2={paddingLeft + chartW}
              y2={gy}
              stroke={theme.colors.border}
              strokeWidth={1}
              strokeDasharray="4 4"
              opacity={0.4}
            />
          )
        })}

        {/* Bars */}
        {points.map((pt, i) => {
          const step = chartW / points.length
          const x = paddingLeft + i * step + step / 2 - barW / 2
          const barHeight = Math.max(4, (pt.value / maxVal) * chartH * animationProgress)
          const y = paddingTop + chartH - barHeight
          const color = pt.color ?? COLORS[i % COLORS.length]

          return (
            <g key={i}>
              {/* Bar */}
              <rect x={x} y={y} width={barW} height={barHeight} rx={6} fill={color} />
              {/* Value on top of bar */}
              {animationProgress > 0.5 && (
                <text
                  x={x + barW / 2}
                  y={y - 8}
                  textAnchor="middle"
                  fill={color}
                  fontSize={16}
                  fontFamily={theme.typography.number}
                  fontWeight={700}
                >
                  {pt.value}L
                </text>
              )}
              {/* Label below bar */}
              <text
                x={x + barW / 2}
                y={paddingTop + chartH + 26}
                textAnchor="middle"
                fill={theme.colors.mutedText}
                fontSize={14}
                fontFamily={font}
                fontWeight={500}
              >
                {pt.label}
              </text>
            </g>
          )
        })}
      </g>
    )
  }

  if (element.chartType === 'donut') {
    const total = points.reduce((s, p) => s + p.value, 0) || 1
    const r = Math.min(w, h) / 2 - 50
    const innerR = r * 0.62
    let startAngle = -Math.PI / 2

    return (
      <g>
        <rect
          x={-w / 2}
          y={-h / 2}
          width={w}
          height={h}
          rx={theme.radius || 16}
          fill={theme.colors.cardBg || theme.colors.surface}
          stroke={theme.colors.border}
          strokeWidth={1}
          filter="url(#layer-shadow-3)"
        />
        {points.map((pt, i) => {
          const slice = (pt.value / total) * 2 * Math.PI * animationProgress
          const endAngle = startAngle + slice
          const x1 = r * Math.cos(startAngle),
            y1 = r * Math.sin(startAngle)
          const x2 = r * Math.cos(endAngle),
            y2 = r * Math.sin(endAngle)
          const ix1 = innerR * Math.cos(startAngle),
            iy1 = innerR * Math.sin(startAngle)
          const ix2 = innerR * Math.cos(endAngle),
            iy2 = innerR * Math.sin(endAngle)
          const large = slice > Math.PI ? 1 : 0
          const color = pt.color ?? COLORS[i % COLORS.length]
          const result = (
            <path
              key={i}
              d={`M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${ix2} ${iy2} A ${innerR} ${innerR} 0 ${large} 0 ${ix1} ${iy1} Z`}
              fill={color}
            />
          )
          startAngle = endAngle
          return result
        })}
        {element.title && (
          <text y={8} textAnchor="middle" fill={theme.colors.text} fontSize={20} fontFamily={font} fontWeight={600}>
            {element.title}
          </text>
        )}
      </g>
    )
  }

  return (
    <g>
      <rect
        x={-w / 2}
        y={-h / 2}
        width={w}
        height={h}
        rx={16}
        fill={theme.colors.cardBg || theme.colors.surface}
        stroke={theme.colors.border}
      />
      <text textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font}>
        Chart: {element.chartType}
      </text>
    </g>
  )
}
