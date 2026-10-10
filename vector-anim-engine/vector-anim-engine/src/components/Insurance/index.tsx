import React from 'react'
import type { Theme } from '../../schemas'
import { getAssetComponent } from '../../assets/registry'

type CustomerElement = { type: 'customer'; name?: string; age?: number; role?: string; asset?: string }
type PolicyElement = { type: 'policy'; policyType?: string; label?: string }
type ShieldElement = { type: 'shield'; label?: string; covered?: boolean }
type MoneyElement = { type: 'money'; amount?: number; label?: string; currency?: string }
type FinancialGapElement = { type: 'financialGap'; income?: number; assets?: number; liabilities?: number; result?: number }
type AnyInsuranceElement = CustomerElement | PolicyElement | ShieldElement | MoneyElement | FinancialGapElement
type Props = { element: AnyInsuranceElement; theme: Theme; animationProgress?: number }

const POLICY_COLORS: Record<string, string> = { term: '#4F8CFF', wholeLife: '#56D6A0', endowment: '#FFC857', ulip: '#A78BFA' }

export const InsuranceComponent: React.FC<Props> = ({ element, theme, animationProgress = 1 }) => {
  const font = theme.typography.body

  if (element.type === 'customer') {
    const el = element as CustomerElement
    const assetId = el.asset ?? (el.role === 'advisor' ? 'advisor_01' : 'family_father')
    const Comp = getAssetComponent(assetId)
    return (
      <g>
        {Comp && <g transform="translate(-90, -120)"><Comp size={180} color={theme.colors.primary} /></g>}
        {el.name && <text y={80} textAnchor="middle" fill={theme.colors.text} fontSize={22} fontFamily={font} fontWeight={600}>{el.name}</text>}
        {el.age && <text y={106} textAnchor="middle" fill={theme.colors.mutedText} fontSize={18} fontFamily={font}>Age {el.age}</text>}
      </g>
    )
  }

  if (element.type === 'policy') {
    const el = element as PolicyElement
    const pType = el.policyType ?? 'term'
    const color = POLICY_COLORS[pType] ?? theme.colors.primary
    const icons: Record<string, string> = { term: '⏱', wholeLife: '♾', endowment: '📈', ulip: '📊' }
    return (
      <g>
        <rect x={-130} y={-80} width={260} height={160} rx={theme.radius} fill={theme.colors.surface} stroke={color} strokeWidth={2} />
        <text y={-16} textAnchor="middle" fill={color} fontSize={42}>{icons[pType] ?? '📄'}</text>
        <text y={24} textAnchor="middle" fill={theme.colors.text} fontSize={18} fontFamily={font} fontWeight={600}>{el.label ?? pType}</text>
      </g>
    )
  }

  if (element.type === 'shield') {
    const el = element as ShieldElement
    const covered = el.covered !== false
    const color = covered ? theme.colors.secondary : theme.colors.danger
    const ShieldComp = getAssetComponent('shield_01')
    return (
      <g>
        {ShieldComp && <g transform="translate(-80, -80)"><ShieldComp size={160} color={color} /></g>}
        {el.label && <text y={100} textAnchor="middle" fill={color} fontSize={20} fontFamily={font} fontWeight={600}>{el.label}</text>}
      </g>
    )
  }

  if (element.type === 'money') {
    const el = element as MoneyElement
    const currency = el.currency ?? '₹'
    const MoneyComp = getAssetComponent('money_01')
    const fmtAmt = (v: number) => v >= 10000000 ? `${(v/10000000).toFixed(1)}Cr` : v >= 100000 ? `${(v/100000).toFixed(1)}L` : v.toLocaleString('en-IN')
    return (
      <g>
        {MoneyComp && <g transform="translate(-70, -70)"><MoneyComp size={140} color={theme.colors.accent} /></g>}
        {el.amount !== undefined && <text y={90} textAnchor="middle" fill={theme.colors.accent} fontSize={24} fontFamily={font} fontWeight={700}>{currency}{fmtAmt(el.amount)}</text>}
        {el.label && <text y={116} textAnchor="middle" fill={theme.colors.mutedText} fontSize={16} fontFamily={font}>{el.label}</text>}
      </g>
    )
  }

  if (element.type === 'financialGap') {
    const el = element as FinancialGapElement
    const income = el.income ?? 0
    const assets = el.assets ?? 0
    const gap = el.result ?? Math.max(0, income - assets)
    const total = income || 1
    const bw = 800, bh = 50
    const ip = (income / total) * animationProgress
    const ap = Math.min(assets / total, 1) * animationProgress
    const gp = Math.min(gap / total, 1) * animationProgress
    return (
      <g>
        <text y={-40} textAnchor="middle" fill={theme.colors.text} fontSize={18} fontFamily={font} fontWeight={600}>Financial Gap Analysis</text>
        <rect x={-bw/2} y={-bh/2} width={bw} height={bh} rx={0} fill={theme.colors.primary} />
        <rect x={-bw/2 + bw * ip} y={-bh/2} width={bw * ap} height={bh} fill={theme.colors.secondary} />
        <rect x={-bw/2 + bw * (ip + ap)} y={-bh/2} width={bw * gp} height={bh} fill={theme.colors.danger} />
        <rect x={-bw/2} y={-bh/2} width={bw} height={bh} rx={8} fill="none" stroke={theme.colors.border} strokeWidth={2} />
        <text x={-bw/2 + 10} y={bh/2 + 24} fill={theme.colors.primary} fontSize={14} fontFamily={font}>Income</text>
        <text x={-bw/2 + bw * ip + 10} y={bh/2 + 24} fill={theme.colors.secondary} fontSize={14} fontFamily={font}>Assets</text>
        <text x={bw/2 - 10} y={bh/2 + 24} textAnchor="end" fill={theme.colors.danger} fontSize={14} fontFamily={font}>Gap</text>
      </g>
    )
  }

  return <g />
}
