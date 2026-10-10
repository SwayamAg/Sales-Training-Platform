import React from 'react'
import type { Theme } from '../../schemas'

type TimelineEvent = { label: string; time?: string; description?: string; color?: string }
type TimelineElement = { type: 'timeline'; events: TimelineEvent[]; orientation?: 'horizontal' | 'vertical' }
type Props = { element: TimelineElement; animationProgress: number; theme: Theme; width?: number }

export const TimelineComponent: React.FC<Props> = ({ element, animationProgress, theme, width = 1400 }) => {
  const events = element.events
  const spacing = (width - 60) / Math.max(events.length - 1, 1)
  const font = theme.typography.body
  const lineProgress = Math.min(1, animationProgress * 1.5)
  const lineWidth = (width - 60) * lineProgress
  return (
    <g transform={`translate(${-width/2 + 30}, 0)`}>
      <line x1={0} y1={0} x2={lineWidth} y2={0} stroke={theme.colors.border} strokeWidth={3} strokeLinecap="round" />
      {events.map((evt, i) => {
        const x = i * spacing
        const p = Math.max(0, Math.min(1, (animationProgress - i * 0.12) / 0.4))
        const color = evt.color ?? theme.colors.primary
        const above = i % 2 === 0
        return (
          <g key={i} transform={`translate(${x}, 0)`} opacity={p}>
            <circle r={14} fill={theme.colors.background} stroke={color} strokeWidth={3} />
            <circle r={8} fill={color} />
            <text y={above ? -28 : 32} textAnchor="middle" fill={theme.colors.text} fontSize={18} fontFamily={font} fontWeight={600}>{evt.label}</text>
            {evt.time && <text y={above ? -50 : 54} textAnchor="middle" fill={theme.colors.mutedText} fontSize={14} fontFamily={font}>{evt.time}</text>}
          </g>
        )
      })}
    </g>
  )
}
