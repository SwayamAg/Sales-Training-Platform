import React from 'react'
import type { Theme, ComparisonItem } from '../../schemas'

type ComparisonElement = { type: 'comparison'; items: ComparisonItem[]; title?: string; width?: number; height?: number }
type Props = { element: ComparisonElement; animationProgress: number; theme: Theme }

export const ComparisonComponent: React.FC<Props> = ({ element, animationProgress, theme }) => {
  const items = element.items
  // Card width comfortably bounded
  const cardW = Math.min(420, Math.max(340, 1000 / items.length - 24))
  const featCount = items.reduce((m, it) => Math.max(m, it.features?.length ?? 0), 0)
  const cardH = 150 + featCount * 46
  const totalW = items.length * (cardW + 24)
  const font = theme.typography.body

  return (
    <g>
      {element.title && (
        <g transform={`translate(0, ${-cardH / 2 - 40})`}>
          <rect
            x={-Math.min(560, totalW / 2 + 60)}
            y={-24}
            width={Math.min(1120, totalW + 120)}
            height={46}
            rx={23}
            fill={theme.colors.cardBg || theme.colors.surface}
            stroke={theme.colors.border}
            strokeWidth={1}
            fillOpacity={0.8}
          />
          <text
            y={6}
            textAnchor="middle"
            fill={theme.colors.text}
            fontSize={24}
            fontFamily={font}
            fontWeight={700}
            letterSpacing="0.2px"
          >
            {element.title}
          </text>
        </g>
      )}
      {items.map((item, i) => {
        const p = Math.max(0, Math.min(1, (animationProgress - i * 0.15) / 0.6))
        const x = -totalW / 2 + i * (cardW + 24)
        const hl = item.highlighted
        const border = hl ? (item.color ?? theme.colors.accent) : theme.colors.border
        const bg = hl ? (theme.colors.cardBg ?? theme.colors.surface) : theme.colors.surface
        return (
          <g key={i} transform={`translate(${x + cardW / 2}, 0)`} opacity={p}>
            {/* Card Background */}
            <rect
              x={-cardW / 2}
              y={-cardH / 2}
              width={cardW}
              height={cardH}
              rx={theme.radius || 16}
              fill={bg}
              stroke={border}
              strokeWidth={hl ? 2 : 1}
              filter="url(#layer-shadow-3)"
            />
            {/* Top decorative accent bar */}
            <rect
              x={-cardW / 2}
              y={-cardH / 2}
              width={cardW}
              height={6}
              rx={3}
              fill={hl ? theme.colors.accent : theme.colors.primary}
              fillOpacity={hl ? 1 : 0.4}
            />
            {/* Label */}
            <text
              y={-cardH / 2 + 38}
              textAnchor="middle"
              fill={theme.colors.text}
              fontSize={22}
              fontFamily={font}
              fontWeight={700}
            >
              {item.label}
            </text>
            {/* Value Badge */}
            {item.value !== undefined && (
              <g transform={`translate(0, ${-cardH / 2 + 74})`}>
                <rect
                  x={-cardW / 4}
                  y={-14}
                  width={cardW / 2}
                  height={28}
                  rx={14}
                  fill={hl ? `${theme.colors.accent}20` : `${theme.colors.mutedText}18`}
                />
                <text
                  y={5}
                  textAnchor="middle"
                  fill={hl ? theme.colors.accent : theme.colors.mutedText}
                  fontSize={16}
                  fontFamily={font}
                  fontWeight={600}
                >
                  {String(item.value)}
                </text>
              </g>
            )}
            {/* Feature rows */}
            {item.features?.map((feat, fi) => (
              <g key={fi} transform={`translate(0, ${-cardH / 2 + 116 + fi * 46})`}>
                <rect
                  x={-cardW / 2 + 16}
                  y={-18}
                  width={cardW - 32}
                  height={38}
                  rx={8}
                  fill={feat.present ? `${theme.colors.secondary}18` : `${theme.colors.danger}18`}
                  stroke={feat.present ? `${theme.colors.secondary}35` : `${theme.colors.danger}35`}
                  strokeWidth={1}
                />
                <text
                  y={6}
                  textAnchor="middle"
                  fill={feat.present ? theme.colors.secondary : theme.colors.danger}
                  fontSize={16}
                  fontFamily={font}
                  fontWeight={500}
                >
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
