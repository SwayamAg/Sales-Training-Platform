import React from 'react'
import type { Theme } from '../../schemas'
import { getAssetComponent } from '../../assets/registry'

type IconElement = { type: 'icon'; icon: string; size?: number; color?: string }
type Props = { element: IconElement; theme: Theme }

export const IconComponent: React.FC<Props> = ({ element, theme }) => {
  const size = element.size ?? 80
  const color = element.color ?? theme.colors.primary
  const Comp = getAssetComponent(element.icon)
  if (!Comp) {
    return (
      <g>
        <circle r={size/2} fill={theme.colors.surface} stroke={theme.colors.border} strokeWidth={2} />
        <text y={8} textAnchor="middle" fill={theme.colors.mutedText} fontSize={20}>?</text>
      </g>
    )
  }
  return (
    <g transform={`translate(${-size/2}, ${-size/2})`}>
      <Comp size={size} color={color} />
    </g>
  )
}
