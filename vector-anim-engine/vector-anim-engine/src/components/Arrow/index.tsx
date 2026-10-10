import React from 'react'
import type { Theme } from '../../schemas'

type ArrowPoint = { element: string; anchor: string } | { x: number; y: number }
type ArrowElementType = { id: string; type: 'arrow'; from: ArrowPoint; to: ArrowPoint; style?: 'solid' | 'dashed' | 'dotted'; color?: string; label?: string }
type Props = { element: ArrowElementType; resolvedFrom: { x: number; y: number }; resolvedTo: { x: number; y: number }; drawProgress: number; theme: Theme; debug?: boolean }

export const ArrowComponent: React.FC<Props> = ({ element, resolvedFrom, resolvedTo, drawProgress, theme }) => {
  const color = element.color ?? theme.colors.primary
  const markerId = `arrowhead-${element.id}`
  const dx = resolvedTo.x - resolvedFrom.x
  const dy = resolvedTo.y - resolvedFrom.y
  const length = Math.sqrt(dx * dx + dy * dy)
  const dasharray = element.style === 'dashed' ? '12,6' : element.style === 'dotted' ? '3,6' : undefined
  const totalLength = length
  const dashOffset = totalLength * (1 - drawProgress)
  const midX = (resolvedFrom.x + resolvedTo.x) / 2
  const midY = (resolvedFrom.y + resolvedTo.y) / 2
  return (
    <g>
      <defs>
        <marker id={markerId} markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill={color} />
        </marker>
      </defs>
      <line x1={resolvedFrom.x} y1={resolvedFrom.y} x2={resolvedTo.x} y2={resolvedTo.y}
        stroke={color} strokeWidth={3}
        strokeDasharray={dasharray ?? `${totalLength}`}
        strokeDashoffset={dashOffset}
        markerEnd={`url(#${markerId})`}
        strokeLinecap="round" />
      {element.label && (
        <text x={midX} y={midY - 10} textAnchor="middle" fill={color} fontSize={18} fontFamily="Inter, sans-serif">{element.label}</text>
      )}
    </g>
  )
}
