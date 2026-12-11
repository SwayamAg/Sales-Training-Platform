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

export const MARGIN = 80;
export const PRESENTER_ZONE = { width: 440, height: 420 };
export const ITEM_GAP = 28;

export function clampToCanvas(
  pos: ResolvedPosition,
  elementSize: { width: number; height: number },
  canvas: CanvasSize
): ResolvedPosition {
  let x = pos.x;
  let y = pos.y;
  const ew = Math.min(elementSize.width / 2, canvas.width / 2 - MARGIN - 10);
  const eh = Math.min(elementSize.height / 2, canvas.height / 2 - MARGIN - 10);

  // Strict boundary clamping with generous MARGIN (80px)
  const minX = MARGIN + ew;
  const maxX = canvas.width - MARGIN - ew;
  const minY = MARGIN + eh;
  const maxY = canvas.height - MARGIN - eh;

  x = Math.max(minX, Math.min(x, maxX));
  y = Math.max(minY, Math.min(y, maxY));

  // Clamping to stay out of presenter zone at bottom-right
  const pZoneLeft = canvas.width - PRESENTER_ZONE.width;
  const pZoneTop = canvas.height - PRESENTER_ZONE.height;

  const eRight = x + ew;
  const eBottom = y + eh;

  if (eRight > pZoneLeft && eBottom > pZoneTop) {
    const pushLeftDist = eRight - pZoneLeft;
    const pushUpDist = eBottom - pZoneTop;

    if (pushLeftDist < pushUpDist) {
      x -= pushLeftDist + 16;
    } else {
      y -= pushUpDist + 16;
    }
  }

  // Re-clamp strictly within margins
  x = Math.max(minX, Math.min(x, maxX));
  y = Math.max(minY, Math.min(y, maxY));

  return { x, y };
}

export function nudgeIfOverlapping(
  pos: ResolvedPosition,
  elementSize: { width: number; height: number },
  boundsRegistry: BoundsRegistry,
  canvas: CanvasSize,
  currentId?: string
): ResolvedPosition {
  let currentPos = { ...pos };
  const ew = elementSize.width / 2;
  const eh = elementSize.height / 2;
  const area = Math.max(1, elementSize.width * elementSize.height);

  // Iterate to stack or displace away from existing other elements
  for (let attempt = 0; attempt < 6; attempt++) {
    const overlapping: ElementBounds[] = [];

    for (const [id, bounds] of boundsRegistry.entries()) {
      if (currentId && id === currentId) {
        continue; // Never check collision against self
      }

      const eLeft = currentPos.x - ew;
      const eTop = currentPos.y - eh;
      const eRight = currentPos.x + ew;
      const eBottom = currentPos.y + eh;

      const bLeft = bounds.x;
      const bTop = bounds.y;
      const bRight = bounds.x + bounds.width;
      const bBottom = bounds.y + bounds.height;

      const overlapW = Math.max(0, Math.min(eRight, bRight) - Math.max(eLeft, bLeft));
      const overlapH = Math.max(0, Math.min(eBottom, bBottom) - Math.max(eTop, bTop));

      const overlap = overlapW * overlapH;
      const overlapRatio = overlap / Math.min(area, bounds.width * bounds.height);

      if (overlapRatio > 0.08) {
        overlapping.push(bounds);
      }
    }

    if (overlapping.length === 0) {
      break;
    }

    // When elements overlap (especially items sharing columns like 'right' / 'center_right'):
    // Stack vertically downwards so each item sits clearly below the preceding item
    const maxBottom = Math.max(...overlapping.map((b) => b.y + b.height));
    const nextY = maxBottom + ITEM_GAP + eh;

    // Boundary for bottom elements (reserving margin + space for bottom captions)
    const maxAllowedY = canvas.height - MARGIN - 160 - eh;  // keep clear of the 150px caption band

    if (nextY <= maxAllowedY) {
      currentPos.y = nextY;
    } else {
      // If we overshoot bottom, try placing above the cluster
      const minTop = Math.min(...overlapping.map((b) => b.y));
      const prevY = minTop - ITEM_GAP - eh;

      if (prevY - eh >= MARGIN + 40) {
        currentPos.y = prevY;
      } else {
        // Fallback: nudge horizontally towards the center or right, but stay strictly within canvas
        const maxRight = Math.max(...overlapping.map((b) => b.x + b.width));
        if (maxRight + ITEM_GAP + ew <= canvas.width - MARGIN - (currentPos.y > canvas.height - PRESENTER_ZONE.height ? PRESENTER_ZONE.width : 0)) {
          currentPos.x = maxRight + ITEM_GAP + ew;
        } else {
          const minLeft = Math.min(...overlapping.map((b) => b.x));
          currentPos.x = Math.max(MARGIN + ew, minLeft - ITEM_GAP - ew);
        }
      }
      break;
    }

    currentPos = clampToCanvas(currentPos, elementSize, canvas);
  }

  return clampToCanvas(currentPos, elementSize, canvas);
}

export function resolvePosition(
  position: Position | undefined,
  elementSize: { width: number; height: number },
  canvas: CanvasSize,
  boundsRegistry: BoundsRegistry,
  currentId?: string
): ResolvedPosition {
  if (!position) return { x: canvas.width / 2, y: canvas.height / 2 };

  if (typeof position === 'string') {
    const ew = elementSize.width / 2;
    const eh = elementSize.height / 2;

    let resolved: ResolvedPosition;
    switch (position) {
      case 'top_left':
        resolved = { x: MARGIN + ew, y: MARGIN + eh };
        break;
      case 'top_center':
      case 'top':
        resolved = { x: canvas.width / 2, y: MARGIN + eh };
        break;
      case 'top_right':
        resolved = { x: canvas.width - MARGIN - ew, y: MARGIN + eh };
        break;
      case 'center_left':
      case 'left':
        resolved = { x: MARGIN + ew + 20, y: canvas.height * 0.44 };
        break;
      case 'center':
        resolved = { x: canvas.width / 2, y: canvas.height * 0.42 };
        break;
      case 'center_right':
      case 'right':
        // Clean baseline (48% height) so center_right items never overlap top_right items
        resolved = { x: canvas.width - MARGIN - ew - 20, y: canvas.height * 0.48 };
        break;
      case 'bottom_left':
        resolved = { x: MARGIN + ew, y: canvas.height - MARGIN - eh - 80 };
        break;
      case 'bottom_center':
        resolved = { x: canvas.width / 2, y: canvas.height - MARGIN - eh - 30 };
        break;
      case 'bottom_right':
        resolved = { x: canvas.width - MARGIN - PRESENTER_ZONE.width - ew, y: canvas.height - MARGIN - eh - 80 };
        break;
      default:
        resolved = { x: canvas.width / 2, y: canvas.height / 2 };
        break;
    }

    resolved = clampToCanvas(resolved, elementSize, canvas);
    resolved = nudgeIfOverlapping(resolved, elementSize, boundsRegistry, canvas, currentId);
    return clampToCanvas(resolved, elementSize, canvas);
  }

  if ('anchor' in position) {
    const bounds = boundsRegistry.get(position.anchor);
    if (!bounds) return { x: canvas.width / 2, y: canvas.height / 2 };
    const pt = getAnchorPoint(bounds, position.location);
    const resolved = { x: pt.x + (position.offset?.x || 0), y: pt.y + (position.offset?.y || 0) };
    return clampToCanvas(resolved, elementSize, canvas);
  }

  return clampToCanvas(position as ResolvedPosition, elementSize, canvas);
}

export function getAnchorPoint(bounds: ElementBounds, anchor: AnchorPoint): ResolvedPosition {
  return bounds.anchorPoints[anchor] || bounds.anchorPoints.center || { x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 };
}
