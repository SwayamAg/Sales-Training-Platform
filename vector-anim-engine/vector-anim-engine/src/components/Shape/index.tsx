import React from 'react'
import type { Theme } from '../../schemas'

type ShapeElement = {
  type: 'shape'
  shape: 'rectangle' | 'circle' | 'line' | 'arrow'
  width?: number
  height?: number
  color?: string
  strokeColor?: string
  strokeWidth?: number
}

type Props = {
  element: ShapeElement
  theme: Theme
  drawProgress: number
}

export const ShapeComponent: React.FC<Props> = ({ element, theme, drawProgress }) => {
  const fill = element.color ?? theme.colors.surface
  const stroke = element.strokeColor ?? theme.colors.border
  const sw = element.strokeWidth ?? 2
  const w = element.width ?? 200
  const h = element.height ?? 200

  switch (element.shape) {
    case 'rectangle':
      return (
        <rect
          x={-w / 2}
          y={-h / 2}
          width={w}
          height={h}
          rx={theme.radius * 0.5}
          fill={fill}
          stroke={stroke}
          strokeWidth={sw}
        />
      )
    case 'circle':
      return (
        <circle
          r={Math.min(w, h) / 2}
          fill={fill}
          stroke={stroke}
          strokeWidth={sw}
        />
      )
    case 'line': {
      return (
        <line
          x1={-w / 2}
          y1={0}
          x2={-w / 2 + w * drawProgress}
          y2={0}
          stroke={stroke}
          strokeWidth={sw}
          strokeLinecap="round"
        />
      )
    }
    case 'arrow': {
      const markerId = `shape-arrow-${Math.abs(w).toFixed(0)}`
      return (
        <g>
          <defs>
            <marker id={markerId} markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
              <polygon points="0 0, 10 3.5, 0 7" fill={stroke} />
            </marker>
          </defs>
          <line
            x1={-w / 2}
            y1={0}
            x2={-w / 2 + w * drawProgress - 10}
            y2={0}
            stroke={stroke}
            strokeWidth={sw}
            strokeLinecap="round"
            markerEnd={`url(#${markerId})`}
          />
        </g>
      )
    }
    default:
      return (
        <rect
          x={-w / 2}
          y={-h / 2}
          width={w}
          height={h}
          rx={8}
          fill={fill}
          stroke={stroke}
          strokeWidth={sw}
        />
      )
  }
}
