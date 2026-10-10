import React from 'react'
import type { Theme } from '../../schemas'
import { getAssetComponent } from '../../assets/registry'

type IllustrationElement = { type: 'illustration'; asset: string; width?: number; height?: number }
type Props = { element: IllustrationElement; theme: Theme }

export const IllustrationComponent: React.FC<Props> = ({ element, theme }) => {
  const size = Math.min(element.width ?? 280, element.height ?? 280)
  const Comp = getAssetComponent(element.asset)
  if (!Comp) {
    return (
      <g>
        <rect x={-size/2} y={-size/2} width={size} height={size} rx={16} fill={theme.colors.surface} stroke={theme.colors.border} strokeWidth={2} />
        <text y={8} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18}>{element.asset}</text>
      </g>
    )
  }
  return (
    <g transform={`translate(${-size/2}, ${-size/2})`}>
      <Comp size={size} color={theme.colors.primary} />
    </g>
  )
}
