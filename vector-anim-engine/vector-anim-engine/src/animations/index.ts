import type { Animation, EasingType } from '../schemas'
import { applyEasing } from './easing'

export type AnimationContext = {
  frame: number
  fps: number
  sceneStartFrame: number
}

function secToFrames(seconds: number, fps: number): number {
  return Math.round(seconds * fps)
}

function clamp01(t: number): number {
  return Math.max(0, Math.min(1, t))
}

function animProgress(anim: Animation, localFrame: number, fps: number): number {
  const startFrame = secToFrames(anim.start, fps)
  const durationFrames = secToFrames(anim.duration, fps)
  if (durationFrames === 0) return localFrame >= startFrame ? 1 : 0
  const t = (localFrame - startFrame) / durationFrames
  return clamp01(t)
}

export function computeOpacity(
  animations: Animation[],
  elementId: string,
  localFrame: number,
  fps: number
): number {
  let opacity = 1
  let hasFadeIn = false

  for (const anim of animations) {
    if (anim.target !== elementId) continue
    const t = animProgress(anim, localFrame, fps)
    const eased = applyEasing(anim.easing as EasingType | undefined, t)

    if (anim.action === 'fadeIn') {
      const from = (anim as any).from ?? 0
      const to = (anim as any).to ?? 1
      const startFrame = secToFrames(anim.start, fps)
      if (localFrame < startFrame) {
        opacity = Math.min(opacity, from)
      } else {
        opacity = Math.min(opacity, from + (to - from) * eased)
      }
      hasFadeIn = true
    } else if (anim.action === 'fadeOut') {
      const from = (anim as any).from ?? 1
      const to = (anim as any).to ?? 0
      const startFrame = secToFrames(anim.start, fps)
      if (localFrame >= startFrame) {
        opacity = Math.min(opacity, from + (to - from) * eased)
      }
    }
  }

  if (hasFadeIn) {
    const fadeInAnim = animations.find(a => a.target === elementId && a.action === 'fadeIn')
    if (fadeInAnim) {
      const startFrame = secToFrames(fadeInAnim.start, fps)
      if (localFrame < startFrame) opacity = 0
    }
  }

  return clamp01(opacity)
}

export function computeTransform(
  animations: Animation[],
  elementId: string,
  localFrame: number,
  fps: number
): string {
  const transforms: string[] = []

  for (const anim of animations) {
    if (anim.target !== elementId) continue
    const t = animProgress(anim, localFrame, fps)
    const eased = applyEasing(anim.easing as EasingType | undefined, t)

    if (anim.action === 'scale') {
      const from = (anim as any).from ?? 1
      const to = (anim as any).to
      const startFrame = secToFrames(anim.start, fps)
      const scaleVal = localFrame < startFrame ? from : from + (to - from) * eased
      transforms.push(`scale(${scaleVal})`)
    } else if (anim.action === 'rotate') {
      const from = (anim as any).from ?? 0
      const to = (anim as any).to
      const startFrame = secToFrames(anim.start, fps)
      const rotVal = localFrame < startFrame ? from : from + (to - from) * eased
      transforms.push(`rotate(${rotVal}deg)`)
    } else if (anim.action === 'pulse') {
      const startFrame = secToFrames(anim.start, fps)
      const durationFrames = secToFrames(anim.duration, fps)
      const intensity = (anim as any).intensity ?? 0.05
      if (localFrame >= startFrame && localFrame <= startFrame + durationFrames) {
        const pulseT = (localFrame - startFrame) / durationFrames
        const pulsed = 1 + intensity * Math.sin(pulseT * Math.PI * 4)
        transforms.push(`scale(${pulsed})`)
      }
    } else if (anim.action === 'shake') {
      const startFrame = secToFrames(anim.start, fps)
      const durationFrames = secToFrames(anim.duration, fps)
      if (localFrame >= startFrame && localFrame <= startFrame + durationFrames) {
        const shakeT = (localFrame - startFrame) / durationFrames
        const offset = 8 * Math.sin(shakeT * Math.PI * 10) * (1 - shakeT)
        transforms.push(`translateX(${offset}px)`)
      }
    }
  }

  return transforms.join(' ')
}

export function computeCounterValue(
  animations: Animation[],
  elementId: string,
  targetValue: number,
  localFrame: number,
  fps: number
): number {
  for (const anim of animations) {
    if (anim.target !== elementId || anim.action !== 'counter') continue
    const from = (anim as any).from ?? 0
    const to = (anim as any).to ?? targetValue
    const t = animProgress(anim, localFrame, fps)
    const eased = applyEasing(anim.easing as EasingType | undefined, t)
    const startFrame = secToFrames(anim.start, fps)
    if (localFrame < startFrame) return from
    return from + (to - from) * eased
  }
  return targetValue
}

export function computeTypeTextProgress(
  animations: Animation[],
  elementId: string,
  localFrame: number,
  fps: number
): number {
  for (const anim of animations) {
    if (anim.target !== elementId || anim.action !== 'typeText') continue
    const t = animProgress(anim, localFrame, fps)
    const startFrame = secToFrames(anim.start, fps)
    if (localFrame < startFrame) return 0
    return t
  }
  return 1
}

export function computeDrawProgress(
  animations: Animation[],
  elementId: string,
  localFrame: number,
  fps: number
): number {
  for (const anim of animations) {
    if (anim.target !== elementId || anim.action !== 'draw') continue
    const t = animProgress(anim, localFrame, fps)
    const eased = applyEasing(anim.easing as EasingType | undefined, t)
    const startFrame = secToFrames(anim.start, fps)
    if (localFrame < startFrame) return 0
    return eased
  }
  return 1
}

export function computeAnimatedStyle(
  animations: Animation[],
  elementId: string,
  localFrame: number,
  fps: number
): { opacity: number; transform: string } {
  return {
    opacity: computeOpacity(animations, elementId, localFrame, fps),
    transform: computeTransform(animations, elementId, localFrame, fps)
  }
}
