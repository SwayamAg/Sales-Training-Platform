import React from 'react'
import type { Theme } from '../../schemas'
import { getAssetComponent } from '../../assets/registry'

type IllustrationElement = {
  type: 'illustration'
  asset: string
  width?: number
  height?: number
  layer?: number
  color?: string
}

type Props = { element: IllustrationElement; theme: Theme }

export const IllustrationComponent: React.FC<Props> = ({ element, theme }) => {
  const size = Math.min(element.width ?? 240, element.height ?? 240)
  const Comp = getAssetComponent(element.asset)
  if (!Comp) {
    return (
      <g>
        <rect
          x={-size / 2}
          y={-size / 2}
          width={size}
          height={size}
          rx={16}
          fill={theme.colors.surface}
          stroke={theme.colors.border}
          strokeWidth={2}
        />
        <text y={8} textAnchor="middle" fill={theme.colors.mutedText} fontSize={16}>
          {element.asset}
        </text>
      </g>
    )
  }

  // Z-axis / Layer-aware depth:
  // Layer 2: standard background illustration
  // Layer 3: midground elevated (darker gradient backdrop, sharp border)
  // Layer 4+: foreground prominent (deep card pill, vibrant contrasting tones)
  const layer = element.layer ?? 2
  const isForeground = layer >= 3

  const primaryColor = element.color || (isForeground ? theme.colors.accent : theme.colors.primary)
  const ringOpacity1 = isForeground ? 0.18 : 0.08
  const ringOpacity2 = isForeground ? 0.1 : 0.04

  return (
    <g>
      {/* Dynamic ambient backdrop rings based on depth */}
      <circle cx={0} cy={0} r={size * 0.58} fill={primaryColor} fillOpacity={ringOpacity1} />
      <circle cx={0} cy={0} r={size * 0.5} fill={primaryColor} fillOpacity={ringOpacity2} />
      {isForeground && (
        <circle
          cx={0}
          cy={0}
          r={size * 0.46}
          fill={theme.colors.surfaceHover || '#1e293b'}
          stroke={primaryColor}
          strokeWidth={1.5}
          strokeOpacity={0.4}
        />
      )}
      <g transform={`translate(${-size / 2}, ${-size / 2})`}>
        <Comp size={size} color={primaryColor} />
      </g>
    </g>
  )
}
