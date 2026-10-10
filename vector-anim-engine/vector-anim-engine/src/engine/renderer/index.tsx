import React from 'react'
import { useCurrentFrame, useVideoConfig, AbsoluteFill, Sequence } from 'remotion'
import type { AnimationProject, Scene, Background, Theme } from '../../schemas'
import { resolveTheme } from '../../themes'
import { computeCameraTransform } from '../camera'
import { computeElementBounds } from '../compiler'
import { resolvePosition, BoundsRegistry } from '../compiler/positionResolver'
import { DEFAULT_SIZES } from '../compiler/defaultSizes'
import { computeTransitionIn, computeTransitionOut, getTransitionFrames } from '../transitions'
import { ElementRenderer } from '../../components'

function BackgroundRenderer({
  background,
  theme,
  width,
  height,
}: {
  background?: Background
  theme: Theme
  width: number
  height: number
}) {
  if (!background || background.type === 'solid') {
    return <rect x={0} y={0} width={width} height={height} fill={background?.color ?? theme.colors.background} />
  }

  if (background.type === 'gradient' && background.gradient) {
    const g = background.gradient
    const gradId = 'bg-linear-grad'
    const isH = g.direction === 'horizontal'
    const isDiag = g.direction === 'diagonal'

    const x1 = isDiag ? '0%' : isH ? '0%' : '50%'
    const y1 = isDiag ? '0%' : isH ? '50%' : '0%'
    const x2 = isDiag ? '100%' : isH ? '100%' : '50%'
    const y2 = isDiag ? '100%' : isH ? '50%' : '100%'

    return (
      <>
        <defs>
          <linearGradient id={gradId} x1={x1} y1={y1} x2={x2} y2={y2}>
            <stop offset="0%" stopColor={g.from} />
            <stop offset="100%" stopColor={g.to} />
          </linearGradient>
        </defs>
        <rect x={0} y={0} width={width} height={height} fill={`url(#${gradId})`} />
      </>
    )
  }

  return <rect x={0} y={0} width={width} height={height} fill={theme.colors.background} />
}

type SceneRendererProps = {
  scene: Scene
  theme: Theme
  canvasSize: { width: number; height: number }
  fps: number
  debug?: boolean
  transitionInProgress?: number // 0 to 1
  transitionOutProgress?: number // 0 to 1
}

export function SceneRenderer({
  scene,
  theme,
  canvasSize,
  fps,
  debug,
  transitionInProgress,
  transitionOutProgress,
}: SceneRendererProps): JSX.Element {
  const localFrame = useCurrentFrame()

  // Build bounds registry
  const boundsRegistry: BoundsRegistry = new Map()
  const sortedEls = [...scene.elements].sort((a, b) => (a.layer ?? 2) - (b.layer ?? 2))

  for (const el of sortedEls) {
    const ds = DEFAULT_SIZES[el.type] ?? { width: 300, height: 200 }
    const size = {
      width: ('width' in el && (el as any).width) ? (el as any).width : ds.width,
      height: ('height' in el && (el as any).height) ? (el as any).height : ds.height,
    }
    const pos = resolvePosition(el.position, size, canvasSize, boundsRegistry)
    boundsRegistry.set(
      el.id,
      computeElementBounds(pos.x - size.width / 2, pos.y - size.height / 2, size.width, size.height)
    )
  }

  // Camera transform
  const camera = computeCameraTransform(scene, localFrame, fps)
  const cameraTx = `translate(${camera.translateX}, ${camera.translateY}) scale(${camera.scale})`

  // Transition styling
  let containerStyle: React.CSSProperties = {
    position: 'absolute',
    width: '100%',
    height: '100%',
  }

  if (transitionInProgress !== undefined && transitionInProgress < 1) {
    const tin = computeTransitionIn(scene.transition, transitionInProgress)
    if (tin.opacity !== undefined) containerStyle.opacity = tin.opacity
    if (tin.clipPath) containerStyle.clipPath = tin.clipPath
    if (tin.transform) containerStyle.transform = tin.transform
    if (tin.filter) containerStyle.filter = tin.filter
  } else if (transitionOutProgress !== undefined && transitionOutProgress > 0) {
    if (scene.transition) {
      const tout = computeTransitionOut(scene.transition, transitionOutProgress)
      if (tout.opacity !== undefined) containerStyle.opacity = tout.opacity
      if (tout.clipPath) containerStyle.clipPath = tout.clipPath
      if (tout.transform) containerStyle.transform = tout.transform
      if (tout.filter) containerStyle.filter = tout.filter
    }
  }

  return (
    <div style={containerStyle}>
      <svg
        width={canvasSize.width}
        height={canvasSize.height}
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          display: 'block',
        }}
      >
        {/* Layer 0: Background */}
        <BackgroundRenderer background={scene.background} theme={theme} width={canvasSize.width} height={canvasSize.height} />

        {/* Camera Root Group */}
        <g
          transform={cameraTx}
          style={{
            transformOrigin: `${canvasSize.width / 2}px ${canvasSize.height / 2}px`,
          }}
        >
          {/* Elements sorted into SVG visual hierarchy */}
          {sortedEls.map((element) => (
            <ElementRenderer
              key={element.id}
              element={element}
              animations={scene.animations}
              localFrame={localFrame}
              fps={fps}
              canvasSize={canvasSize}
              boundsRegistry={boundsRegistry}
              theme={theme}
              debug={debug}
            />
          ))}
        </g>

        {/* Layer 7: Reserved Avatar Placeholder */}
        {/* Future talking AI advisor / character layer can be composited here */}

        {/* Debug HUD */}
        {debug && (
          <g pointerEvents="none">
            <rect x={16} y={16} width={380} height={96} rx={8} fill="rgba(10, 15, 30, 0.85)" stroke="#4F8CFF" strokeWidth={1} />
            <text x={28} y={40} fill="#56D6A0" fontSize={14} fontFamily="monospace" fontWeight={700}>
              DEBUG OVERLAY
            </text>
            <text x={28} y={60} fill="#FFFFFF" fontSize={13} fontFamily="monospace">
              Scene: {scene.id} | Duration: {scene.duration}s
            </text>
            <text x={28} y={78} fill="#AAB4CC" fontSize={12} fontFamily="monospace">
              Frame: {localFrame} / {Math.round(scene.duration * fps)} | Elements: {scene.elements.length}
            </text>
            <text x={28} y={96} fill="#FFC857" fontSize={12} fontFamily="monospace">
              Camera: zoom={camera.scale.toFixed(2)} pan=({camera.translateX.toFixed(0)}, {camera.translateY.toFixed(0)})
            </text>
          </g>
        )}
      </svg>
    </div>
  )
}

export type ProjectRendererProps = {
  project: AnimationProject
  debug?: boolean
}

export function ProjectRenderer({ project, debug }: ProjectRendererProps): JSX.Element {
  const { width, height, fps } = useVideoConfig()
  const theme = resolveTheme(project)
  const canvasSize = { width, height }

  // Build sequential continuous timeline
  let currentStartFrame = 0
  const sceneEntries = project.scenes.map((scene) => {
    const durationFrames = Math.max(1, Math.round(scene.duration * fps))
    const transitionFrames = getTransitionFrames(scene.transition, fps)
    const entry = {
      scene,
      startFrame: currentStartFrame,
      durationFrames,
      transitionFrames,
    }
    // Continuity overlap: next scene begins earlier by transitionFrames
    currentStartFrame += durationFrames - transitionFrames
    return entry
  })

  return (
    <AbsoluteFill style={{ backgroundColor: theme.colors.background, overflow: 'hidden' }}>
      {sceneEntries.map(({ scene, startFrame, durationFrames }, index) => {
        return (
          <Sequence key={scene.id || index} from={startFrame} durationInFrames={durationFrames}>
            <SceneRenderer
              scene={scene}
              theme={theme}
              canvasSize={canvasSize}
              fps={fps}
              debug={debug}
            />
          </Sequence>
        )
      })}
    </AbsoluteFill>
  )
}
