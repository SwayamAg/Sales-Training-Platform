import React from 'react'
import type { Theme, ComparisonItem } from '../../schemas'

type ComparisonElement = { type: 'comparison'; items: ComparisonItem[]; title?: string }
type Props = { element: ComparisonElement; animationProgress: number; theme: Theme }

export const ComparisonComponent: React.FC<Props> = ({ element, animationProgress, theme }) => {
  const items = element.items
  const cardW = Math.min(380, 1380 / items.length - 20)
  const featCount = items.reduce((m, it) => Math.max(m, it.features?.length ?? 0), 0)
  const cardH = 140 + featCount * 44
  const totalW = items.length * (cardW + 20)
  const font = theme.typography.body
  return (
    <g>
      {element.title && (
        <text y={-cardH/2 - 30} textAnchor="middle" fill={theme.colors.text} fontSize={28} fontFamily={font} fontWeight={600}>{element.title}</text>
      )}
      {items.map((item, i) => {
        const p = Math.max(0, Math.min(1, (animationProgress - i * 0.15) / 0.6))
        const x = -totalW/2 + i * (cardW + 20)
        const hl = item.highlighted
        const border = hl ? (item.color ?? theme.colors.accent) : theme.colors.border
        const bg = hl ? (theme.colors.cardBg ?? theme.colors.surface) : theme.colors.surface
        return (
          <g key={i} transform={`translate(${x + cardW/2}, 0)`} opacity={p}>
            <rect x={-cardW/2} y={-cardH/2} width={cardW} height={cardH} rx={theme.radius} fill={bg} stroke={border} strokeWidth={hl ? 2 : 1} />
            {hl && <rect x={-cardW/2} y={-cardH/2} width={cardW} height={6} rx={3} fill={border} />}
            <text y={-cardH/2 + 38} textAnchor="middle" fill={theme.colors.text} fontSize={22} fontFamily={font} fontWeight={700}>{item.label}</text>
            {item.value !== undefined && (
              <text y={-cardH/2 + 72} textAnchor="middle" fill={theme.colors.accent} fontSize={18} fontFamily={font}>{String(item.value)}</text>
            )}
            {item.features?.map((feat, fi) => (
              <g key={fi} transform={`translate(0, ${-cardH/2 + 110 + fi * 44})`}>
                <rect x={-cardW/2 + 12} y={-18} width={cardW - 24} height={36} rx={6} fill={feat.present ? `${theme.colors.secondary}22` : `${theme.colors.danger}22`} />
                <text y={8} textAnchor="middle" fill={feat.present ? theme.colors.secondary : theme.colors.danger} fontSize={17} fontFamily={font}>
                  {feat.present ? '✓' : '✗'} {feat.text}
                </text>
              </g>
            ))}
          </g>
        )
      })}
    </g>
  )
}
