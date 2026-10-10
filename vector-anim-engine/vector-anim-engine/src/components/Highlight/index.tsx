import React from 'react'
import type { Theme } from '../../schemas'
import type { ElementBounds } from '../../engine/compiler/positionResolver'

type HighlightElement = { type: 'highlight'; target: string; color?: string; style?: 'box' | 'underline' | 'glow' }
type Props = { element: HighlightElement; targetBounds: ElementBounds | null; animationProgress: number; theme: Theme }

export const HighlightComponent: React.FC<Props> = ({ element, targetBounds, animationProgress, theme }) => {
  if (!targetBounds) return null
  
  const { width, height } = targetBounds
  const color = element.color || theme.colors.accent || '#FFD700'
  const style = element.style || 'box'
  const pad = 10
  
  if (style === 'underline') {
    return (
      <line
        x1={-width/2} y1={height/2 + 5}
        x2={-width/2 + width * animationProgress} y2={height/2 + 5}
        stroke={color} strokeWidth={4} strokeLinecap="round"
      />
    )
  }
  
  if (style === 'glow') {
    return (
      <rect
        x={-width/2 - pad} y={-height/2 - pad}
        width={width + pad*2} height={height + pad*2}
        rx={8} fill="none" stroke={color} strokeWidth={8}
        opacity={animationProgress * 0.5} filter="blur(4px)"
      />
    )
  }
  
  // box
  return (
    <rect
      x={-width/2 - pad} y={-height/2 - pad}
      width={width + pad*2} height={height + pad*2}
      rx={8} fill="none" stroke={color} strokeWidth={4}
      strokeDasharray={((width + height) * 2 + pad*8)}
      strokeDashoffset={((width + height) * 2 + pad*8) * (1 - animationProgress)}
    />
  )
}
