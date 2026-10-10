import type { Transition } from '../../schemas'

export type TransitionState = {
  opacity: number
  clipPath?: string
  transform?: string
  filter?: string
}

export function getTransitionFrames(transition: Transition | undefined, fps: number): number {
  if (!transition) return 0
  if (transition.type === 'matchCut') return 0
  return Math.round((transition.duration ?? 0.5) * fps)
}

export function computeTransitionOut(transition: Transition, t: number): TransitionState {
  switch (transition.type) {
    case 'fade': return { opacity: 1 - t }
    case 'wipe': {
      const dir = transition.direction ?? 'right'
      const pct = t * 100
      const clipMap: Record<string, string> = {
        right: `inset(0 ${pct}% 0 0)`,
        left: `inset(0 0 0 ${pct}%)`,
        up: `inset(${pct}% 0 0 0)`,
        down: `inset(0 0 ${pct}% 0)`
      }
      return { opacity: 1, clipPath: clipMap[dir] ?? clipMap.right }
    }
    case 'slide': {
      const dir = transition.direction ?? 'left'
      const translateMap: Record<string, string> = {
        left: `translateX(-${t * 100}%)`,
        right: `translateX(${t * 100}%)`,
        up: `translateY(-${t * 100}%)`,
        down: `translateY(${t * 100}%)`
      }
      return { opacity: 1 - t * 0.3, transform: translateMap[dir] ?? translateMap.left }
    }
    case 'zoom': return { opacity: 1 - t, transform: `scale(${1 + t * 0.2})` }
    case 'blur': return { opacity: 1 - t, filter: `blur(${t * 20}px)` }
    case 'shapeReveal': return { opacity: 1, clipPath: `circle(${(1 - t) * 50}% at 50% 50%)` }
    case 'matchCut': return { opacity: t < 0.5 ? 1 : 0 }
    default: return { opacity: 1 - t }
  }
}

export function computeTransitionIn(transition: Transition | undefined, t: number): TransitionState {
  if (!transition) return { opacity: t }
  switch (transition.type) {
    case 'fade': return { opacity: t }
    case 'wipe': {
      const dir = transition.direction ?? 'right'
      const pct = (1 - t) * 100
      const clipMap: Record<string, string> = {
        right: `inset(0 0 0 ${pct}%)`,
        left: `inset(0 ${pct}% 0 0)`,
        up: `inset(0 0 ${pct}% 0)`,
        down: `inset(${pct}% 0 0 0)`
      }
      return { opacity: 1, clipPath: clipMap[dir] ?? clipMap.right }
    }
    case 'slide': {
      const dir = transition.direction ?? 'left'
      const pct = (1 - t) * 100
      const translateMap: Record<string, string> = {
        left: `translateX(${pct}%)`,
        right: `translateX(-${pct}%)`,
        up: `translateY(${pct}%)`,
        down: `translateY(-${pct}%)`
      }
      return { opacity: 0.7 + t * 0.3, transform: translateMap[dir] ?? translateMap.left }
    }
    case 'zoom': return { opacity: t, transform: `scale(${0.8 + t * 0.2})` }
    case 'blur': return { opacity: t, filter: `blur(${(1 - t) * 20}px)` }
    case 'shapeReveal': return { opacity: 1, clipPath: `circle(${t * 50}% at 50% 50%)` }
    case 'matchCut': return { opacity: t > 0.5 ? 1 : 0 }
    default: return { opacity: t }
  }
}
