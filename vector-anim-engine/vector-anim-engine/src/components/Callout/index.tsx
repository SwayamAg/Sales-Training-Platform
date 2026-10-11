import React from 'react'
import type { Theme } from '../../schemas'

const VARIANT_COLORS: Record<string, string> = { info: 'primary', warning: 'accent', success: 'secondary', danger: 'danger' }
const VARIANT_ICONS: Record<string, string> = { info: 'ℹ', warning: '⚠', success: '✓', danger: '✗' }

type CalloutElement = { type: 'callout'; text: string; variant?: 'info' | 'warning' | 'success' | 'danger' }
type QuestionElement = { type: 'question'; question: string; answer?: string }
type Props = { element: CalloutElement | QuestionElement; width?: number; height?: number; theme: Theme }

export const CalloutComponent: React.FC<Props> = ({ element, width = 620, height = 140, theme }) => {
  const radius = theme.radius
  const filterId = `shadow_${element.type}_${Math.random().toString(36).slice(2, 8)}`

  const shadowFilter = (
    <defs>
      <filter id={filterId} x="-4%" y="-4%" width="108%" height="116%">
        <feDropShadow dx="0" dy="4" stdDeviation="8" floodColor="#000000" floodOpacity="0.25" />
      </filter>
    </defs>
  )

  if (element.type === 'question') {
    const el = element as QuestionElement
    const h = el.answer ? 220 : height
    return (
      <g>
        {shadowFilter}
        <rect x={-width/2} y={-h/2} width={width} height={h} rx={radius} fill={theme.colors.surface} stroke={theme.colors.border} strokeWidth={1} filter={`url(#${filterId})`} />
        <rect x={-width/2} y={-h/2} width={5} height={h} rx={2} fill={theme.colors.accent} />
        <text x={-width/2 + 20} y={-h/2 + 32} fill={theme.colors.accent} fontSize={22} fontWeight={700}>❓</text>
        <foreignObject x={-width/2 + 48} y={-h/2 + 14} width={width - 68} height={h - 28}>
          <div xmlns="http://www.w3.org/1999/xhtml" style={{ fontFamily: theme.typography.body, color: theme.colors.text }}>
            <div style={{ fontSize: 24, fontWeight: 600, color: theme.colors.accent, marginBottom: 8 }}>{el.question}</div>
            {el.answer && <div style={{ fontSize: 20, color: theme.colors.secondary, marginTop: 8 }}>✓ {el.answer}</div>}
          </div>
        </foreignObject>
      </g>
    )
  }

  const el = element as CalloutElement
  const variant = el.variant ?? 'info'
  const accentKey = VARIANT_COLORS[variant] ?? 'primary'
  const accentColor = (theme.colors as any)[accentKey] ?? theme.colors.primary
  const icon = VARIANT_ICONS[variant] ?? ''

  return (
    <g>
      {shadowFilter}
      <rect x={-width/2} y={-height/2} width={width} height={height} rx={radius} fill={theme.colors.surface} stroke={accentColor} strokeWidth={1.5} strokeOpacity={0.4} filter={`url(#${filterId})`} />
      <rect x={-width/2} y={-height/2} width={5} height={height} rx={2} fill={accentColor} />
      <text x={-width/2 + 20} y={4} fill={accentColor} fontSize={22} fontWeight={700} dominantBaseline="middle">{icon}</text>
      <foreignObject x={-width/2 + 48} y={-height/2 + 10} width={width - 68} height={height - 20}>
        <div xmlns="http://www.w3.org/1999/xhtml" style={{ fontFamily: theme.typography.body, fontSize: 21, color: theme.colors.text, lineHeight: '1.5', display: 'flex', alignItems: 'center', height: '100%' }}>{el.text}</div>
      </foreignObject>
    </g>
  )
}
