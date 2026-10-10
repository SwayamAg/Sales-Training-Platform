import React from 'react';
import type { Theme } from '../../schemas';

type Animation = any; // Placeholder until schemas are defined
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

export const TextElementComponent: React.FC<BaseComponentProps> = ({ element, animations, localFrame, fps, resolvedPosition, theme, debug }) => {
  const { text, style: textStyle, width = 400, height = 200 } = element;
  
  const getStyle = () => {
    switch(textStyle) {
      case 'title': return { fontFamily: 'Inter', fontSize: '64px', fontWeight: 'bold', color: theme.colors.text || 'white', letterSpacing: '-1px' };
      case 'subtitle': return { fontFamily: 'Inter', fontSize: '40px', fontWeight: 600, color: theme.colors.text || 'white' };
      case 'body': return { fontFamily: 'Inter', fontSize: '28px', fontWeight: 'normal', color: theme.colors.mutedText || '#aaa' };
      case 'caption': return { fontFamily: 'Inter', fontSize: '20px', fontWeight: 'normal', color: theme.colors.mutedText || '#aaa' };
      case 'label': return { fontFamily: 'Inter', fontSize: '24px', fontWeight: 500, color: theme.colors.primary || '#00f' };
      case 'highlight': return { fontFamily: 'Inter', fontSize: '36px', fontWeight: 'bold', color: theme.colors.primary || '#00f', backgroundColor: theme.colors.surface, padding: '4px 8px', borderRadius: '4px' };
      default: return { fontFamily: 'Inter', fontSize: '28px', fontWeight: 'normal', color: theme.colors.text || 'white' };
    }
  };

  // typeText animation logic mock
  const typeTextAnim = animations.find((a: any) => a.type === 'typeText');
  let displayedText = text;
  if (typeTextAnim) {
    const progress = Math.min(1, Math.max(0, (localFrame - typeTextAnim.startFrame) / (typeTextAnim.duration || 1)));
    const charsToShow = Math.floor(progress * text.length);
    displayedText = text.substring(0, charsToShow);
  }

  return (
    <foreignObject x={-width/2} y={-height/2} width={width} height={height} overflow="visible">
      <div style={{ ...getStyle(), display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', width: '100%', height: '100%' }}>
        {displayedText}
      </div>
    </foreignObject>
  );
};
