import React from 'react'
import type { Theme } from '../../schemas'

type CalculationLine = { id: string; label: string; value?: number; prefix?: string; suffix?: string; operator?: string; highlighted?: boolean; isResult?: boolean }
type CalculationElement = { type: 'calculation'; lines: CalculationLine[]; showTotal?: boolean }
type Props = { element: CalculationElement; animationProgress: number; theme: Theme }

function fmtVal(line: CalculationLine): string {
  if (line.value === undefined) return ''
  const p = line.prefix ?? ''
  const s = line.suffix ?? ''
  const v = Math.abs(line.value) >= 10000000
    ? `${(line.value / 10000000).toFixed(1)}Cr`
    : Math.abs(line.value) >= 100000
    ? `${(line.value / 100000).toFixed(1)}L`
    : line.value.toLocaleString('en-IN')
  return `${p}${v}${s}`
}

export const CalculationComponent: React.FC<Props> = ({ element, animationProgress, theme }) => {
  const lines = element.lines
  const lineH = 70
  const totalH = lines.length * lineH
  const font = theme.typography.body
  return (
    <g transform={`translate(0, ${-totalH/2})`}>
      {lines.map((line, i) => {
        const p = Math.max(0, Math.min(1, animationProgress * lines.length - i))
        const y = i * lineH + lineH / 2
        const isResult = line.isResult
        const isHL = line.highlighted
        const bg = isResult ? `${theme.colors.accent}33` : isHL ? `${theme.colors.primary}22` : 'none'
        return (
          <g key={line.id} transform={`translate(0, ${y})`} opacity={p}>
            {bg !== 'none' && <rect x={-350} y={-28} width={700} height={56} rx={8} fill={bg} />}
            {line.operator && (
              <text x={-310} y={10} textAnchor="middle" fill={isResult ? theme.colors.accent : theme.colors.mutedText} fontSize={32} fontFamily={font} fontWeight={700}>{line.operator}</text>
            )}
            <text x={-250} y={10} textAnchor="start" fill={isResult ? theme.colors.accent : theme.colors.text} fontSize={isResult ? 34 : 26} fontFamily={font} fontWeight={isResult ? 700 : 400}>{line.label}</text>
            {line.value !== undefined && (
              <text x={330} y={10} textAnchor="end" fill={isResult ? theme.colors.accent : theme.colors.text} fontSize={isResult ? 34 : 26} fontFamily={font} fontWeight={700}>{fmtVal(line)}</text>
            )}
          </g>
        )
      })}
    </g>
  )
}
