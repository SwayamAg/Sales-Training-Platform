import type { Scene, EasingType } from '../../schemas'
import { applyEasing } from '../../animations/easing'

export type CameraTransform = {
  translateX: number
  translateY: number
  scale: number
}

export const identityCamera: CameraTransform = { translateX: 0, translateY: 0, scale: 1 }

const SEMANTIC_CAMERA_OFFSETS: Record<string, { x: number; y: number }> = {
  top: { x: 0, y: -200 },
  top_left: { x: -400, y: -200 },
  top_center: { x: 0, y: -200 },
  top_right: { x: 400, y: -200 },
  center_left: { x: -400, y: 0 },
  center: { x: 0, y: 0 },
  center_right: { x: 400, y: 0 },
  bottom_left: { x: -400, y: 200 },
  bottom_center: { x: 0, y: 200 },
  bottom_right: { x: 400, y: 200 }
}

function secToFrames(sec: number, fps: number): number { return Math.round(sec * fps) }
function clamp01(t: number): number { return Math.max(0, Math.min(1, t)) }

export function computeCameraTransform(scene: Scene, localFrame: number, fps: number): CameraTransform {
  let transform: CameraTransform = { ...identityCamera }

  if (scene.camera && scene.camera.initial) {
    transform = {
      translateX: scene.camera.initial.x,
      translateY: scene.camera.initial.y,
      scale: scene.camera.initial.zoom
    }
  }

  if (scene.camera && scene.camera.keyframes && scene.camera.keyframes.length > 0) {
    const kfs = [...scene.camera.keyframes].sort((a, b) => a.time - b.time)
    const frameTime = localFrame / fps
    for (let i = 0; i < kfs.length - 1; i++) {
      const kf1 = kfs[i]
      const kf2 = kfs[i + 1]
      if (frameTime >= kf1.time && frameTime <= kf2.time) {
        const segDuration = kf2.time - kf1.time
        const t = clamp01((frameTime - kf1.time) / segDuration)
        const eased = applyEasing(kf2.easing as EasingType | undefined, t)
        transform = {
          translateX: kf1.x + (kf2.x - kf1.x) * eased,
          translateY: kf1.y + (kf2.y - kf1.y) * eased,
          scale: kf1.zoom + (kf2.zoom - kf1.zoom) * eased
        }
        break
      }
    }
    const lastKf = kfs[kfs.length - 1]
    if (frameTime > lastKf.time) {
      transform = { translateX: lastKf.x, translateY: lastKf.y, scale: lastKf.zoom }
    }
  }

  for (const anim of scene.animations) {
    if (anim.target !== 'camera') continue
    const startFrame = secToFrames(anim.start, fps)
    const durationFrames = secToFrames(anim.duration, fps)
    if (localFrame < startFrame) continue
    const rawT = durationFrames === 0 ? 1 : (localFrame - startFrame) / durationFrames
    const t = clamp01(rawT)
    const eased = applyEasing(anim.easing as EasingType | undefined, t)
    if (anim.action === 'cameraZoom') {
      const zoom = (anim as any).zoom ?? 1
      transform.scale = 1 + (zoom - 1) * eased
    } else if (anim.action === 'cameraPan') {
      const fromPos = (anim as any).from ?? 'center'
      const toPos = (anim as any).to ?? 'center'
      const fromOffset = SEMANTIC_CAMERA_OFFSETS[fromPos] ?? { x: 0, y: 0 }
      const toOffset = SEMANTIC_CAMERA_OFFSETS[toPos] ?? { x: 0, y: 0 }
      transform.translateX = fromOffset.x + (toOffset.x - fromOffset.x) * eased
      transform.translateY = fromOffset.y + (toOffset.y - fromOffset.y) * eased
    }
  }

  return transform
}

export function cameraTransformToCSS(transform: CameraTransform): string {
  return `translate(${transform.translateX}px, ${transform.translateY}px) scale(${transform.scale})`
}

export function cameraTransformToSVG(transform: CameraTransform): string {
  return `translate(${transform.translateX}, ${transform.translateY}) scale(${transform.scale})`
}
