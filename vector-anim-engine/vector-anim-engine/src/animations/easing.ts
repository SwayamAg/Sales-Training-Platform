import type { EasingType } from '../schemas'

export type EasingFn = (t: number) => number

export const easings: Record<EasingType, EasingFn> = {
  linear: (t) => t,
  easeIn: (t) => t * t * t,
  easeOut: (t) => 1 - Math.pow(1 - t, 3),
  easeInOut: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  spring: (t) =>
    1 -
    (Math.cos(t * Math.PI * (0.2 + 2.5 * t * t * t)) *
      Math.pow(1 - t, 2.2) +
      (1 - t)) *
      (1 - t),
  smooth: (t) => t * t * (3 - 2 * t),
}

export function applyEasing(easing: EasingType | undefined, t: number): number {
  const fn = easings[easing || 'linear'] || easings.linear
  return fn(t)
}

export function interpolate(
  from: number,
  to: number,
  t: number,
  easing?: EasingType
): number {
  const eased = applyEasing(easing, Math.max(0, Math.min(1, t)))
  return from + (to - from) * eased
}

export function interpolateColor(
  from: string,
  to: string,
  t: number,
  easing?: EasingType
): string {
  // A simplified color interpolator. Remotion has interpolateColors, but for completeness:
  // Assumes hex colors for simplicity, or falls back to step
  const parseHex = (hex: string) => {
    let c = hex.replace('#', '')
    if (c.length === 3) c = c.split('').map((char) => char + char).join('')
    return [
      parseInt(c.substring(0, 2), 16) || 0,
      parseInt(c.substring(2, 4), 16) || 0,
      parseInt(c.substring(4, 6), 16) || 0,
    ]
  }
  
  if (!from.startsWith('#') || !to.startsWith('#')) {
    return t < 0.5 ? from : to
  }

  const [r1, g1, b1] = parseHex(from)
  const [r2, g2, b2] = parseHex(to)

  const eased = applyEasing(easing, Math.max(0, Math.min(1, t)))
  
  const r = Math.round(r1 + (r2 - r1) * eased)
  const g = Math.round(g1 + (g2 - g1) * eased)
  const b = Math.round(b1 + (b2 - b1) * eased)

  return `rgb(${r}, ${g}, ${b})`
}
