import { Position, AnchorPoint } from '../../schemas';

export type CanvasSize = { width: number; height: number };
export type ResolvedPosition = { x: number; y: number };

export type ElementBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
  anchorPoints: Record<AnchorPoint, ResolvedPosition>;
};

export type BoundsRegistry = Map<string, ElementBounds>;

export function resolvePosition(
  position: Position | undefined,
  elementSize: { width: number; height: number },
  canvas: CanvasSize,
  boundsRegistry: BoundsRegistry
): ResolvedPosition {
  if (!position) return { x: 0, y: 0 };

  if (typeof position === 'string') {
    // Semantic position
    const map: Record<string, ResolvedPosition> = {
      'top': { x: 960, y: 120 },
      'top_left': { x: 200, y: 120 },
      'top_center': { x: 960, y: 120 },
      'top_right': { x: 1720, y: 120 },
      'center_left': { x: 200, y: 540 },
      'center': { x: 960, y: 540 },
      'center_right': { x: 1720, y: 540 },
      'bottom_left': { x: 200, y: 900 },
      'bottom_center': { x: 960, y: 900 },
      'bottom_right': { x: 1720, y: 900 },
    };
    return map[position] || { x: canvas.width / 2, y: canvas.height / 2 };
  }
  
  if ('anchor' in position) {
    const bounds = boundsRegistry.get(position.anchor);
    if (!bounds) return { x: 0, y: 0 };
    const pt = getAnchorPoint(bounds, position.location);
    return {
      x: pt.x + (position.offset?.x || 0),
      y: pt.y + (position.offset?.y || 0)
    };
  }
  
  return position as ResolvedPosition;
}

export function getAnchorPoint(bounds: ElementBounds, anchor: AnchorPoint): ResolvedPosition {
  return bounds.anchorPoints[anchor];
}
