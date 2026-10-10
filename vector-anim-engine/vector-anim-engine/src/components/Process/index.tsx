import React from 'react'
import type { Theme } from '../../schemas'

type ProcessStep = { id: string; label: string; description?: string; status?: 'pending' | 'active' | 'complete' }
type ProcessElement = { type: 'process'; steps: ProcessStep[]; orientation?: 'horizontal' | 'vertical' }
type Props = { element: ProcessElement; animationProgress: number; theme: Theme; width?: number }

export const ProcessComponent: React.FC<Props> = ({ element, animationProgress, theme, width = 1400 }) => {
  const steps = element.steps
  const spacing = width / steps.length
  const r = 36
  const font = theme.typography.body
  return (
    <g transform={`translate(${-width/2 + spacing/2}, 0)`}>
      {steps.map((step, i) => {
        const x = i * spacing
        const p = Math.max(0, Math.min(1, animationProgress * steps.length - i))
        const isComplete = step.status === 'complete'
        const isActive = step.status === 'active'
        const color = isComplete ? theme.colors.secondary : isActive ? theme.colors.primary : theme.colors.border
        return (
          <g key={step.id} transform={`translate(${x}, 0)`} opacity={p}>
            {i < steps.length - 1 && (
              <line x1={r + 8} y1={0} x2={spacing - r - 8} y2={0} stroke={theme.colors.border} strokeWidth={2} strokeDasharray={isComplete ? undefined : '6,4'} />
            )}
            <circle r={r} fill={theme.colors.surface} stroke={color} strokeWidth={3} />
            {isComplete ? (
              <text y={8} textAnchor="middle" fill={theme.colors.secondary} fontSize={28}>✓</text>
            ) : (
              <text y={8} textAnchor="middle" fill={color} fontSize={22} fontWeight={700}>{i + 1}</text>
            )}
            <text y={r + 24} textAnchor="middle" fill={theme.colors.text} fontSize={18} fontFamily={font} fontWeight={600}>{step.label}</text>
            {step.description && <text y={r + 46} textAnchor="middle" fill={theme.colors.mutedText} fontSize={14} fontFamily={font}>{step.description}</text>}
          </g>
        )
      })}
    </g>
  )
}
