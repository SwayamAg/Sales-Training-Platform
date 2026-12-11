// Captions: room for three lines of 32px text across most of a 1920px frame
export const CAPTION_SIZE = { width: 1600, height: 150 };

export const DEFAULT_SIZES: Record<string, { width: number; height: number }> = {
  text: { width: 560, height: 72 },
  richText: { width: 560, height: 72 },
  shape: { width: 180, height: 180 },
  icon: { width: 100, height: 100 },
  illustration: { width: 240, height: 240 },
  number: { width: 340, height: 180 },
  metric: { width: 300, height: 200 },
  callout: { width: 620, height: 140 },
  highlight: { width: 360, height: 70 },
  arrow: { width: 180, height: 40 },
  chart: { width: 560, height: 380 },
  comparison: { width: 1200, height: 460 },
  timeline: { width: 1400, height: 180 },
  process: { width: 1200, height: 260 },
  calculation: { width: 640, height: 520 },
  question: { width: 700, height: 180 },
  progressBar: { width: 540, height: 70 },
  customer: { width: 220, height: 300 },
  policy: { width: 240, height: 180 },
  shield: { width: 180, height: 200 },
  money: { width: 180, height: 180 },
  financialGap: { width: 800, height: 180 },
  table: { width: 900, height: 400 },
  flowchart: { width: 1100, height: 360 },
  checklist: { width: 500, height: 400 },
  infoCard: { width: 400, height: 300 },
};

export function getElementSize(el: any): { width: number; height: number } {
  if (el.width && el.height) {
    return { width: el.width, height: el.height };
  }
  if (el.type === 'text') {
    if (el.style === 'title' || el.style === 'heading') {
      return { width: el.width || 720, height: el.height || 100 };
    }
    if (el.style === 'subtitle') {
      return { width: el.width || 640, height: el.height || 80 };
    }
    if (el.style === 'caption') {
      return { width: el.width || CAPTION_SIZE.width, height: el.height || CAPTION_SIZE.height };
    }
    return { width: el.width || 520, height: el.height || 72 };
  }
  const ds = DEFAULT_SIZES[el.type] ?? { width: 300, height: 200 };
  return {
    width: el.width || ds.width,
    height: el.height || ds.height,
  };
}
