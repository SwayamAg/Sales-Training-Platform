import React from 'react'
import type { Theme } from '../../schemas'
import { getAssetComponent } from '../../assets/registry'

type IconElement = {
  type: 'icon'
  icon: string
  size?: number
  color?: string
  layer?: number
}

type Props = { element: IconElement; theme: Theme }

export const IconComponent: React.FC<Props> = ({ element, theme }) => {
  const size = element.size ?? 84
  const layer = element.layer ?? 3
  const isForeground = layer >= 3

  // Depth-aware colors: foreground icons pop with accent or secondary, background with muted/primary
  const color = element.color ?? (isForeground ? theme.colors.accent : theme.colors.primary)
  const Comp = getAssetComponent(element.icon)

  if (!Comp) {
    return (
      <g>
        <circle r={size / 2} fill={theme.colors.surface} stroke={theme.colors.border} strokeWidth={2} />
        <text y={8} textAnchor="middle" fill={theme.colors.mutedText} fontSize={20}>
          ?
        </text>
      </g>
    )
  }

  return (
    <g>
      {/* Elevated circular badge backing with subtle border */}
      <circle
        r={size * 0.58}
        fill={theme.colors.cardBg || theme.colors.surface}
        stroke={theme.colors.border || 'rgba(255,255,255,0.12)'}
        strokeWidth={1.5}
      />
      <circle r={size * 0.52} fill={color} fillOpacity={0.12} />
      <g transform={`translate(${-size / 2}, ${-size / 2})`}>
        <Comp size={size} color={color} />
      </g>
    </g>
  )
}
