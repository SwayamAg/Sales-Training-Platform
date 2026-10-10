import React from 'react'
import type { Theme } from '../../schemas'

const VARIANT_COLORS: Record<string, string> = { info: 'primary', warning: 'accent', success: 'secondary', danger: 'danger' }
type CalloutElement = { type: 'callout'; text: string; variant?: 'info' | 'warning' | 'success' | 'danger' }
type QuestionElement = { type: 'question'; question: string; answer?: string }
type Props = { element: CalloutElement | QuestionElement; width?: number; height?: number; theme: Theme }

export const CalloutComponent: React.FC<Props> = ({ element, width = 700, height = 150, theme }) => {
  const radius = theme.radius
  if (element.type === 'question') {
    const el = element as QuestionElement
    const h = el.answer ? 220 : height
    return (
      <g>
        <rect x={-width/2} y={-h/2} width={width} height={h} rx={radius} fill={theme.colors.surface} stroke={theme.colors.border} strokeWidth={1} />
        <rect x={-width/2} y={-h/2} width={6} height={h} rx={radius} fill={theme.colors.accent} />
        <foreignObject x={-width/2 + 20} y={-h/2 + 16} width={width - 40} height={h - 20}>
          <div xmlns="http://www.w3.org/1999/xhtml" style={{ fontFamily: theme.typography.body, color: theme.colors.text }}>
            <div style={{ fontSize: 26, fontWeight: 600, color: theme.colors.accent, marginBottom: 8 }}>{el.question}</div>
            {el.answer && <div style={{ fontSize: 22, color: theme.colors.secondary, marginTop: 8 }}>✓ {el.answer}</div>}
          </div>
        </foreignObject>
      </g>
    )
  }
  const el = element as CalloutElement
  const variant = el.variant ?? 'info'
  const accentKey = VARIANT_COLORS[variant] ?? 'primary'
  const accentColor = theme.colors[accentKey] ?? theme.colors.primary
  return (
    <g>
      <rect x={-width/2} y={-height/2} width={width} height={height} rx={radius} fill={theme.colors.surface} stroke={accentColor} strokeWidth={1.5} strokeOpacity={0.5} />
      <rect x={-width/2} y={-height/2} width={6} height={height} rx={3} fill={accentColor} />
      <foreignObject x={-width/2 + 24} y={-height/2 + 10} width={width - 48} height={height - 20}>
        <div xmlns="http://www.w3.org/1999/xhtml" style={{ fontFamily: theme.typography.body, fontSize: 22, color: theme.colors.text, lineHeight: '1.5', display: 'flex', alignItems: 'center', height: '100%' }}>{el.text}</div>
      </foreignObject>
    </g>
  )
}
