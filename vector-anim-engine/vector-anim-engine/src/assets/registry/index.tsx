import React from 'react';
import { AssetRegistry, AssetDefinition } from '../../schemas';

export const BUILT_IN_ASSETS: AssetRegistry = {
  family_01: { type: 'illustration', category: 'customer', version: '1.0' },
  advisor_01: { type: 'illustration', category: 'sales_advisor', version: '1.0' },
  shield_01: { type: 'icon', category: 'protection', version: '1.0' },
  money_01: { type: 'icon', category: 'financial', version: '1.0' },
  house_01: { type: 'icon', category: 'property', version: '1.0' },
  hospital_01: { type: 'icon', category: 'health', version: '1.0' },
  calendar_01: { type: 'icon', category: 'generic', version: '1.0' },
  education_01: { type: 'icon', category: 'education', version: '1.0' },
  retirement_01: { type: 'icon', category: 'generic', version: '1.0' },
  document_01: { type: 'icon', category: 'generic', version: '1.0' },
  car_01: { type: 'icon', category: 'property', version: '1.0' },
  risk_01: { type: 'icon', category: 'generic', version: '1.0' },
  calculator_01: { type: 'icon', category: 'financial', version: '1.0' },
  chart_01: { type: 'icon', category: 'financial', version: '1.0' },
  heart_01: { type: 'icon', category: 'health', version: '1.0' },
  umbrella_01: { type: 'icon', category: 'protection', version: '1.0' },
  coin_01: { type: 'icon', category: 'financial', version: '1.0' },
  growth_01: { type: 'icon', category: 'financial', version: '1.0' },
  family_father: { type: 'illustration', category: 'customer', version: '1.0' },
  family_mother: { type: 'illustration', category: 'customer', version: '1.0' },
  family_child: { type: 'illustration', category: 'customer', version: '1.0' },
};

export interface AssetComponentProps {
  size?: number;
  color?: string;
  className?: string;
}

const Shield01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <path d="M50 10 L80 25 L80 55 C80 72 65 85 50 90 C35 85 20 72 20 55 L20 25 Z" fill="currentColor" opacity="0.9"/>
    <path d="M38 50 L46 58 L62 42" stroke="white" strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round"/>
  </svg>
);

const Money01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="38" fill="currentColor" opacity="0.15"/>
    <circle cx="50" cy="50" r="32" fill="currentColor" opacity="0.3"/>
    <text x="50" y="58" textAnchor="middle" fill="currentColor" fontSize="36" fontWeight="bold" fontFamily="Arial">₹</text>
  </svg>
);

const House01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <polygon points="50,15 85,50 70,50 70,82 58,82 58,65 42,65 42,82 30,82 30,50 15,50" fill="currentColor" opacity="0.9"/>
  </svg>
);

const Risk01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <polygon points="50,12 90,80 10,80" fill="currentColor" opacity="0.9"/>
    <text x="50" y="72" textAnchor="middle" fill="white" fontSize="36" fontWeight="bold">!</text>
  </svg>
);

const FamilyFather: React.FC<AssetComponentProps> = ({ size = 120, color = 'currentColor', className }) => {
  const width = size / 2;
  return (
    <svg viewBox="0 0 60 120" width={width} height={size} className={className} style={{ color }}>
      <circle cx="30" cy="18" r="14" fill="currentColor"/>
      <rect x="16" y="38" width="28" height="42" rx="6" fill="currentColor" opacity="0.8"/>
      <rect x="10" y="38" width="12" height="36" rx="6" fill="currentColor" opacity="0.7"/>
      <rect x="38" y="38" width="12" height="36" rx="6" fill="currentColor" opacity="0.7"/>
      <rect x="16" y="76" width="12" height="36" rx="6" fill="currentColor" opacity="0.6"/>
      <rect x="32" y="76" width="12" height="36" rx="6" fill="currentColor" opacity="0.6"/>
    </svg>
  );
};

const GenericAsset: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.5"/>
  </svg>
);

const components: Record<string, React.FC<AssetComponentProps>> = {
  shield_01: Shield01,
  money_01: Money01,
  house_01: House01,
  risk_01: Risk01,
  family_father: FamilyFather,
};

export function getAssetComponent(assetId: string): React.FC<AssetComponentProps> | null {
  return components[assetId] || GenericAsset;
}

export function validateAssetExists(assetId: string, registry: AssetRegistry): boolean {
  return !!registry[assetId];
}

export const AssetRenderer: React.FC<{ assetId: string } & AssetComponentProps> = ({ assetId, ...props }) => {
  const Comp = getAssetComponent(assetId);
  return Comp ? <Comp {...props} /> : null;
};
