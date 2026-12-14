import React from 'react';
import type { Theme } from '../../schemas';

type Animation = any;
type AnyElementType = any;

type BaseComponentProps = {
  element: AnyElementType;
  animations: Animation[];
  localFrame: number;
  fps: number;
  resolvedPosition: { x: number; y: number };
  theme: Theme;
  debug?: boolean;
};

// The largest font size (down to min) at which the text wraps into the box without being cut off.
// Estimates the wrap from an average glyph width, since the box hides any overflow.
function fitFont(text: string, base: number, min: number, w: number, h: number, padX: number, padY: number, lh: number): number {
  const len = Math.max(1, (text || '').length);
  for (let size = base; size > min; size -= 2) {
    const perLine = Math.max(1, Math.floor((w - padX * 2) / (size * 0.56)));
    const lines = Math.ceil(len / perLine) + (len > perLine ? 0.4 : 0);  // word breaks leave lines short
    if (lines * size * lh <= h - padY * 2) return size;
  }
  return min;
}

export const TextElementComponent: React.FC<BaseComponentProps> = ({ element, animations, localFrame, fps, resolvedPosition, theme, debug }) => {
  const { text, style: textStyle } = element;
  const isBody = textStyle === 'body';
  const isCaption = textStyle === 'caption';
  const w = element.width || (isBody ? 520 : isCaption ? 1600 : 700);
  const h = element.height || (isBody ? 72 : isCaption ? 150 : 120);

  const typeTextAnim = animations.find((a: any) => a.type === 'typeText');
  let displayedText = text;
  if (typeTextAnim) {
    const progress = Math.min(1, Math.max(0, (localFrame - typeTextAnim.startFrame) / (typeTextAnim.duration || 1)));
    displayedText = text.substring(0, Math.floor(progress * text.length));
  }

  const baseStyle: React.CSSProperties = {
    fontFamily: theme.typography.heading,
    display: 'flex',
    alignItems: 'center',
    justifyContent: isBody ? 'flex-start' : 'center',
    textAlign: isBody ? 'left' : 'center',
    width: '100%',
    height: '100%',
    overflow: 'hidden',
    lineHeight: 1.3,
    padding: isBody ? '8px 24px' : '8px 16px',
    boxSizing: 'border-box',
  };

  let style: React.CSSProperties;
  let backing: JSX.Element | null = null;

  switch (textStyle) {
    case 'title':
    case 'heading':
      style = {
        ...baseStyle,
        fontSize: `${fitFont(text, 56, 28, w, h, 16, 8, 1.3)}px`,
        fontWeight: 'bold',
        color: theme.colors.text,
        letterSpacing: '-0.5px',
        textShadow: '0 2px 12px rgba(0,0,0,0.4)',
      };
      break;
    case 'subtitle':
      style = {
        ...baseStyle,
        fontSize: `${fitFont(text, 36, 22, w, h, 16, 8, 1.3)}px`,
        fontWeight: 600,
        color: theme.colors.text,
        textShadow: '0 1px 8px rgba(0,0,0,0.3)',
      };
      break;
    case 'body':
      style = {
        ...baseStyle,
        fontSize: `${fitFont(text, 26, 18, w, h, 24, 8, 1.3)}px`,
        fontWeight: 600,
        color: theme.colors.text,
        fontFamily: theme.typography.body,
        letterSpacing: '0.2px',
      };
      backing = (
        <g>
          {/* Card background with accent border and subtle shadow for professional badge look */}
          <rect
            x={-w / 2}
            y={-h / 2}
            width={w}
            height={h}
            rx={14}
            fill={theme.colors.cardBg || theme.colors.surface}
            stroke={theme.colors.border || 'rgba(255,255,255,0.1)'}
            strokeWidth={1.5}
            fillOpacity={0.95}
          />
          {/* Decorative left accent pill */}
          <rect
            x={-w / 2}
            y={-h / 2}
            width={6}
            height={h}
            rx={3}
            fill={theme.colors.primary}
          />
          {/* Bullet/indicator dot */}
          <circle
            cx={-w / 2 + 24}
            cy={0}
            r={5}
            fill={theme.colors.accent || theme.colors.primary}
          />
        </g>
      );
      break;
    case 'caption':
      // Subtitles must be readable on a phone: 32px (was 20px) on a near-opaque band
      style = {
        ...baseStyle,
        fontSize: '32px',
        fontWeight: 600,
        lineHeight: 1.25,
        color: theme.colors.text,
        fontFamily: theme.typography.body,
        padding: '10px 28px',
        textShadow: '0 1px 2px rgba(0,0,0,0.35)',
      };
      backing = <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={14} fill={theme.colors.surface} fillOpacity={0.94} />;
      break;
    case 'label':
      style = {
        ...baseStyle,
        fontSize: '22px',
        fontWeight: 600,
        color: theme.colors.primary,
        fontFamily: theme.typography.body,
        textTransform: 'uppercase',
        letterSpacing: '1.5px',
      };
      break;
    case 'highlight':
      style = {
        ...baseStyle,
        fontSize: '32px',
        fontWeight: 'bold',
        color: theme.colors.primary,
      };
      backing = <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h / 2} fill={theme.colors.primary} fillOpacity={0.12} />;
      break;
    default:
      style = { ...baseStyle, fontSize: '24px', fontWeight: 'normal', color: theme.colors.text };
  }

  // Offset text slightly if bullet indicator is rendered in body style
  const foreignX = isBody ? -w / 2 + 18 : -w / 2;
  const foreignW = isBody ? w - 24 : w;

  return (
    <g>
      {backing}
      <foreignObject x={foreignX} y={-h / 2} width={foreignW} height={h} overflow="visible">
        <div style={style}>{displayedText}</div>
      </foreignObject>
    </g>
  );
};
