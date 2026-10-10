import type { AnimationProject, Scene } from '../../schemas'
import { resolveTheme } from '../../themes'
import { buildGlobalTimeline, CompiledSceneEntry, GlobalTimeline } from '../timeline'
import { resolvePosition, BoundsRegistry, ElementBounds, ResolvedPosition } from './positionResolver'
import { DEFAULT_SIZES } from './defaultSizes'

export type { BoundsRegistry, ElementBounds, ResolvedPosition } from './positionResolver'
export type { CompiledSceneEntry, GlobalTimeline } from '../timeline'

export type CompiledScene = {
  id: string
  scene: Scene
  entry: CompiledSceneEntry
  boundsRegistry: BoundsRegistry
  elementOrder: string[]
}

export type CompiledProject = {
  project: AnimationProject
  theme: ReturnType<typeof resolveTheme>
  timeline: GlobalTimeline
  scenes: CompiledScene[]
  canvas: { width: number; height: number }
}

export function computeElementBounds(
  x: number, y: number, width: number, height: number
): ElementBounds {
  return {
    x, y, width, height,
    anchorPoints: {
      top: { x: x + width / 2, y },
      bottom: { x: x + width / 2, y: y + height },
      left: { x, y: y + height / 2 },
      right: { x: x + width, y: y + height / 2 },
      center: { x: x + width / 2, y: y + height / 2 },
      topLeft: { x, y },
      topRight: { x: x + width, y },
      bottomLeft: { x, y: y + height },
      bottomRight: { x: x + width, y: y + height }
    }
  }
}

export function compileScene(scene: Scene, canvas: { width: number; height: number }): CompiledScene {
  const boundsRegistry: BoundsRegistry = new Map()
  const sortedElements = [...scene.elements].sort((a, b) => (a.layer ?? 2) - (b.layer ?? 2))

  for (const el of sortedElements) {
    const defaultSize = DEFAULT_SIZES[el.type] ?? { width: 300, height: 200 }
    const size = {
      width: ('width' in el && (el as any).width) ? (el as any).width : defaultSize.width,
      height: ('height' in el && (el as any).height) ? (el as any).height : defaultSize.height
    }
    const pos = resolvePosition(el.position, size, canvas, boundsRegistry)
    boundsRegistry.set(el.id, computeElementBounds(
      pos.x - size.width / 2,
      pos.y - size.height / 2,
      size.width,
      size.height
    ))
  }

  return {
    id: scene.id,
    scene,
    entry: { sceneId: scene.id, startFrame: 0, endFrame: 0, durationFrames: 0, transitionInFrames: 0, transitionOutFrames: 0 },
    boundsRegistry,
    elementOrder: sortedElements.map(e => e.id)
  }
}

export function compileProject(project: AnimationProject): CompiledProject {
  const theme = resolveTheme(project)
  const canvas = { width: project.project.width, height: project.project.height }
  const fps = project.project.fps
  const timeline = buildGlobalTimeline(project.scenes, fps)

  const compiledScenes: CompiledScene[] = project.scenes.map((scene, i) => {
    const compiled = compileScene(scene, canvas)
    compiled.entry = timeline.scenes[i]
    return compiled
  })

  return { project, theme, timeline, scenes: compiledScenes, canvas }
}
