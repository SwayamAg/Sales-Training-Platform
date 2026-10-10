import type { Scene, Transition } from '../../schemas'

export type CompiledSceneEntry = {
  sceneId: string
  startFrame: number
  endFrame: number
  durationFrames: number
  transitionInFrames: number
  transitionOutFrames: number
}

export type GlobalTimeline = {
  totalFrames: number
  fps: number
  scenes: CompiledSceneEntry[]
}

export function getTransitionFrames(transition: Transition | undefined, fps: number): number {
  if (!transition) return 0
  if (transition.type === 'matchCut') return 0
  return Math.round((transition.duration ?? 0.5) * fps)
}

export function buildGlobalTimeline(scenes: Scene[], fps: number): GlobalTimeline {
  const entries: CompiledSceneEntry[] = []
  let cursor = 0
  for (let i = 0; i < scenes.length; i++) {
    const scene = scenes[i]
    const durationFrames = Math.round(scene.duration * fps)
    const transitionOutFrames = getTransitionFrames(scene.transition, fps)
    const transitionInFrames = i > 0 ? getTransitionFrames(scenes[i - 1].transition, fps) : 0
    entries.push({
      sceneId: scene.id,
      startFrame: cursor,
      endFrame: cursor + durationFrames,
      durationFrames,
      transitionInFrames,
      transitionOutFrames
    })
    cursor += durationFrames - transitionOutFrames
  }
  const totalFrames = entries.length > 0 ? entries[entries.length - 1].endFrame : 0
  return { totalFrames, fps, scenes: entries }
}

export function getScenesAtFrame(
  timeline: GlobalTimeline,
  globalFrame: number
): Array<{ entry: CompiledSceneEntry; localFrame: number }> {
  return timeline.scenes
    .filter(e => globalFrame >= e.startFrame && globalFrame <= e.endFrame)
    .map(e => ({ entry: e, localFrame: globalFrame - e.startFrame }))
}

export function globalFrameToLocalFrame(entry: CompiledSceneEntry, globalFrame: number): number {
  return globalFrame - entry.startFrame
}

export function sceneTimeToGlobalFrame(entry: CompiledSceneEntry, localSeconds: number, fps: number): number {
  return entry.startFrame + Math.round(localSeconds * fps)
}
