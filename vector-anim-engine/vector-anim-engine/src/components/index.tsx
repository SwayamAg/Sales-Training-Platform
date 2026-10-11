import React from 'react'
import type { Animation, Theme, Element } from '../schemas'
import type { BoundsRegistry } from '../engine/compiler'
import {
  computeOpacity,
  computeTransform,
  computeCounterValue,
  computeDrawProgress,
} from '../animations'
import { resolvePosition } from '../engine/compiler/positionResolver'
import { DEFAULT_SIZES, getElementSize } from '../engine/compiler/defaultSizes'
import { TextElementComponent } from './Text'
import { ShapeComponent } from './Shape'
import { ArrowComponent } from './Arrow'
import { NumberComponent } from './Number'
import { CalloutComponent } from './Callout'
import { ComparisonComponent } from './Comparison'
import { ChartComponent } from './Chart'
import { TimelineComponent } from './Timeline'
import { ProcessComponent } from './Process'
import { CalculationComponent } from './Calculation'
import { InsuranceComponent } from './Insurance'
import { IconComponent } from './Icon'
import { IllustrationComponent } from './Illustration'
import { HighlightComponent } from './Highlight'

export type ElementRendererProps = {
  element: Element
  animations: Animation[]
  localFrame: number
  fps: number
  canvasSize: { width: number; height: number }
  boundsRegistry: BoundsRegistry
  theme: Theme
  debug?: boolean
}

export function ElementRenderer({
  element,
  animations,
  localFrame,
  fps,
  canvasSize,
  boundsRegistry,
  theme,
  debug,
}: ElementRendererProps): JSX.Element {
  const size = getElementSize(element)

  const existingBounds = boundsRegistry.get(element.id)
  const pos = existingBounds
    ? { x: existingBounds.x + existingBounds.width / 2, y: existingBounds.y + existingBounds.height / 2 }
    : resolvePosition(element.position, size, canvasSize, boundsRegistry, element.id)
  const opacity = computeOpacity(animations, element.id, localFrame, fps)
  const transform = computeTransform(animations, element.id, localFrame, fps)
  const svgTransform = `translate(${pos.x}, ${pos.y})${transform ? ' ' + transform : ''}`

  function renderInner(): JSX.Element {
    switch (element.type) {
      case 'text':
      case 'richText':
        return (
          <TextElementComponent
            element={element as any}
            animations={animations}
            localFrame={localFrame}
            fps={fps}
            resolvedPosition={pos}
            theme={theme}
            debug={debug}
          />
        )

      case 'shape':
        return (
          <ShapeComponent
            element={element as any}
            theme={theme}
            drawProgress={computeDrawProgress(animations, element.id, localFrame, fps)}
          />
        )

      case 'arrow': {
        const el = element as any
        const getAnchorPos = (point: any) => {
          if (point && 'element' in point) {
            const b = boundsRegistry.get(point.element)
            if (b) {
              const loc = point.anchor || 'center'
              return b.anchorPoints[loc] || b.anchorPoints.center || { x: b.x + b.width / 2, y: b.y + b.height / 2 }
            }
            return pos
          }
          return point || pos
        }
        return (
          <ArrowComponent
            element={el}
            resolvedFrom={getAnchorPos(el.from)}
            resolvedTo={getAnchorPos(el.to)}
            drawProgress={computeDrawProgress(animations, element.id, localFrame, fps)}
            theme={theme}
            debug={debug}
          />
        )
      }

      case 'number':
      case 'metric': {
        const el = element as any
        const currentVal = computeCounterValue(animations, element.id, el.value, localFrame, fps)
        return <NumberComponent element={el} currentValue={currentVal} theme={theme} />
      }

      case 'callout':
      case 'question':
        return <CalloutComponent element={element as any} theme={theme} />

      case 'comparison':
        return (
          <ComparisonComponent
            element={element as any}
            animationProgress={Math.min(1, Math.max(0, localFrame / (fps * 1.5)))}
            theme={theme}
          />
        )

      case 'chart':
        return (
          <ChartComponent
            element={element as any}
            animationProgress={Math.min(1, Math.max(0, localFrame / (fps * 2)))}
            theme={theme}
          />
        )

      case 'timeline':
        return (
          <TimelineComponent
            element={element as any}
            animationProgress={Math.min(1, Math.max(0, localFrame / (fps * 2)))}
            theme={theme}
            width={size.width}
          />
        )

      case 'process':
        return (
          <ProcessComponent
            element={element as any}
            animationProgress={Math.min(1, Math.max(0, localFrame / (fps * 2)))}
            theme={theme}
            width={size.width}
          />
        )

      case 'calculation':
        return (
          <CalculationComponent
            element={element as any}
            animationProgress={Math.min(1, Math.max(0, localFrame / (fps * ((element as any).lines?.length || 4) * 1.2)))}
            theme={theme}
          />
        )

      case 'customer':
      case 'policy':
      case 'shield':
      case 'money':
      case 'financialGap':
        return <InsuranceComponent element={element as any} theme={theme} />

      case 'icon':
        return <IconComponent element={element as any} theme={theme} />

      case 'illustration':
        return <IllustrationComponent element={element as any} theme={theme} />

      case 'highlight': {
        const targetBounds = boundsRegistry.get((element as any).target) ?? null
        return (
          <HighlightComponent
            element={element as any}
            targetBounds={targetBounds}
            animationProgress={opacity}
            theme={theme}
          />
        )
      }

      case 'progressBar': {
        const el = element as any
        const pct = el.max ? el.value / el.max : 0
        const w = size.width
        const h = 50
        return (
          <g>
            <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h / 2} fill={theme.colors.surface} />
            <rect
              x={-w / 2}
              y={-h / 2}
              width={w * pct * Math.min(1, Math.max(0, localFrame / (fps * 1.5)))}
              height={h}
              rx={h / 2}
              fill={el.color ?? theme.colors.primary}
            />
            {el.label && (
              <text y={h / 2 + 24} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={theme.typography.body}>
                {el.label}
              </text>
            )}
          </g>
        )
      }

      default:
        return (
          <g>
            <rect x={-60} y={-30} width={120} height={60} rx={8} fill={theme.colors.surface} />
            <text y={8} textAnchor="middle" fill={theme.colors.mutedText} fontSize={14}>
              {(element as any).type}
            </text>
          </g>
        )
    }
  }

  const layer = element.layer ?? 3
  const filterUrl = layer >= 4 ? 'url(#layer-shadow-4)' : layer === 3 ? 'url(#layer-shadow-3)' : layer === 2 ? 'url(#layer-shadow-2)' : undefined

  return (
    <g transform={svgTransform} opacity={opacity} filter={filterUrl}>
      {renderInner()}
      {debug && (
        <g pointerEvents="none">
          <rect
            x={-size.width / 2}
            y={-size.height / 2}
            width={size.width}
            height={size.height}
            fill="none"
            stroke="#FF3333"
            strokeWidth={1}
            strokeDasharray="4,4"
          />
          <text
            x={-size.width / 2}
            y={-size.height / 2 - 6}
            fill="#FF3333"
            fontSize={12}
            fontFamily="monospace"
            fontWeight={600}
          >
            {element.id} ({element.type})
          </text>
          {/* Center anchor marker */}
          <circle cx={0} cy={0} r={3} fill="#00FFCC" />
        </g>
      )}
    </g>
  )
}

export { TextElementComponent } from './Text'
export { ShapeComponent } from './Shape'
export { ArrowComponent } from './Arrow'
export { NumberComponent, formatNumber } from './Number'
export { CalloutComponent } from './Callout'
export { ComparisonComponent } from './Comparison'
export { ChartComponent } from './Chart'
export { TimelineComponent } from './Timeline'
export { ProcessComponent } from './Process'
export { CalculationComponent } from './Calculation'
export { InsuranceComponent } from './Insurance'
export { IconComponent } from './Icon'
export { IllustrationComponent } from './Illustration'
export { HighlightComponent } from './Highlight'
