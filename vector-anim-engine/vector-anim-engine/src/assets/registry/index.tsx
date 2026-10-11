import React from 'react';
import { AssetRegistry, AssetDefinition } from '../../schemas';

export const BUILT_IN_ASSETS: AssetRegistry = {
  // Existing registered assets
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

  // New pedagogical assets
  lightbulb_01: { type: 'icon', category: 'generic', version: '1.0' },
  target_01: { type: 'icon', category: 'generic', version: '1.0' },
  handshake_01: { type: 'icon', category: 'generic', version: '1.0' },
  clock_01: { type: 'icon', category: 'generic', version: '1.0' },
  piggybank_01: { type: 'icon', category: 'financial', version: '1.0' },
  trophy_01: { type: 'icon', category: 'generic', version: '1.0' },
  checklist_01: { type: 'icon', category: 'generic', version: '1.0' },
  graph_up_01: { type: 'icon', category: 'financial', version: '1.0' },
  lock_01: { type: 'icon', category: 'protection', version: '1.0' },
  star_01: { type: 'icon', category: 'generic', version: '1.0' },
};

export interface AssetComponentProps {
  size?: number;
  color?: string;
  className?: string;
}

// EXISTING COMPONENTS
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

// NEW COMPONENTS FOR EXISTING IDs
const Hospital01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="25" y="30" width="50" height="55" fill="currentColor" opacity="0.15"/>
    <rect x="20" y="40" width="60" height="45" fill="currentColor" opacity="0.9"/>
    <polygon points="50,15 80,40 20,40" fill="currentColor" opacity="0.9"/>
    <path d="M45 55 L45 50 L55 50 L55 55 L60 55 L60 65 L55 65 L55 70 L45 70 L45 65 L40 65 L40 55 Z" fill="white"/>
  </svg>
);

const Calendar01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="20" y="25" width="60" height="60" rx="5" fill="currentColor" opacity="0.15"/>
    <rect x="20" y="35" width="60" height="50" rx="5" fill="currentColor" opacity="0.9"/>
    <rect x="20" y="25" width="60" height="15" rx="5" fill="currentColor" opacity="0.7"/>
    <rect x="32" y="15" width="6" height="15" rx="3" fill="currentColor"/>
    <rect x="62" y="15" width="6" height="15" rx="3" fill="currentColor"/>
    <circle cx="35" cy="55" r="4" fill="white"/>
    <circle cx="50" cy="55" r="4" fill="white"/>
    <circle cx="65" cy="55" r="4" fill="white"/>
    <circle cx="35" cy="70" r="4" fill="white"/>
    <circle cx="50" cy="70" r="4" fill="white"/>
    <circle cx="65" cy="70" r="4" fill="white"/>
  </svg>
);

const Education01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <path d="M20 70 L80 70 L80 85 L20 85 Z" fill="currentColor" opacity="0.3"/>
    <path d="M20 75 L80 75" stroke="currentColor" strokeWidth="2" opacity="0.5"/>
    <polygon points="50,20 85,38 50,56 15,38" fill="currentColor" opacity="0.9"/>
    <polygon points="50,65 75,52 75,43 50,56 25,43 25,52" fill="currentColor" opacity="0.7"/>
    <path d="M80 38 L80 60" stroke="currentColor" strokeWidth="4" opacity="0.9"/>
    <circle cx="80" cy="62" r="3" fill="currentColor"/>
  </svg>
);

const Retirement01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <path d="M20 60 Q50 30 80 60 Z" fill="currentColor" opacity="0.5"/>
    <circle cx="50" cy="45" r="15" fill="currentColor" opacity="0.9"/>
    <path d="M15 60 L85 60" stroke="currentColor" strokeWidth="4" strokeLinecap="round" opacity="0.7"/>
    <path d="M25 65 L75 65" stroke="currentColor" strokeWidth="4" strokeLinecap="round" opacity="0.7"/>
  </svg>
);

const Document01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="25" y="15" width="50" height="70" rx="4" fill="currentColor" opacity="0.15"/>
    <path d="M25 20 L25 85 L75 85 L75 40 L55 20 Z" fill="currentColor" opacity="0.9"/>
    <polygon points="75,40 55,40 55,20" fill="white" opacity="0.5"/>
    <rect x="35" y="45" width="30" height="4" rx="2" fill="white"/>
    <rect x="35" y="55" width="30" height="4" rx="2" fill="white"/>
    <rect x="35" y="65" width="20" height="4" rx="2" fill="white"/>
  </svg>
);

const Car01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="15" y="50" width="70" height="20" rx="5" fill="currentColor" opacity="0.9"/>
    <path d="M25 50 L35 35 L65 35 L75 50 Z" fill="currentColor" opacity="0.7"/>
    <circle cx="30" cy="70" r="10" fill="currentColor" opacity="0.9"/>
    <circle cx="30" cy="70" r="4" fill="white"/>
    <circle cx="70" cy="70" r="10" fill="currentColor" opacity="0.9"/>
    <circle cx="70" cy="70" r="4" fill="white"/>
  </svg>
);

const Calculator01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="25" y="15" width="50" height="70" rx="5" fill="currentColor" opacity="0.9"/>
    <rect x="35" y="25" width="30" height="15" rx="2" fill="white" opacity="0.9"/>
    <rect x="35" y="48" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="46" y="48" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="57" y="48" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="35" y="59" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="46" y="59" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="57" y="59" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="35" y="70" width="19" height="8" rx="2" fill="white" opacity="0.6"/>
    <rect x="57" y="70" width="8" height="8" rx="2" fill="white" opacity="0.6"/>
  </svg>
);

const Chart01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="20" y="20" width="60" height="60" fill="currentColor" opacity="0.15"/>
    <rect x="25" y="60" width="12" height="20" fill="currentColor" opacity="0.5"/>
    <rect x="42" y="45" width="12" height="35" fill="currentColor" opacity="0.7"/>
    <rect x="59" y="25" width="12" height="55" fill="currentColor" opacity="0.9"/>
    <path d="M15 85 L85 85" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/>
    <path d="M15 85 L15 15" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/>
  </svg>
);

const Heart01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <path d="M50 85 Q50 85 20 55 A20 20 0 0 1 50 30 A20 20 0 0 1 80 55 Q80 55 50 85" fill="currentColor" opacity="0.9"/>
    <path d="M25 55 L35 55 L42 40 L50 70 L58 50 L65 55 L75 55" stroke="white" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
  </svg>
);

const Umbrella01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <path d="M15 50 A35 35 0 0 1 85 50 Z" fill="currentColor" opacity="0.9"/>
    <path d="M15 50 Q25 45 32.5 50 Q42.5 45 50 50 Q57.5 45 67.5 50 Q75 45 85 50" fill="white" opacity="0.5"/>
    <path d="M50 50 L50 75 A7 7 0 0 0 60 75" stroke="currentColor" strokeWidth="4" strokeLinecap="round" fill="none" opacity="0.9"/>
    <path d="M50 12 L50 18" stroke="currentColor" strokeWidth="4" strokeLinecap="round" opacity="0.9"/>
  </svg>
);

const Coin01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <ellipse cx="50" cy="70" rx="30" ry="12" fill="currentColor" opacity="0.5"/>
    <ellipse cx="50" cy="60" rx="30" ry="12" fill="currentColor" opacity="0.7"/>
    <ellipse cx="50" cy="50" rx="30" ry="12" fill="currentColor" opacity="0.8"/>
    <ellipse cx="50" cy="40" rx="30" ry="12" fill="currentColor" opacity="0.9"/>
    <path d="M20 40 L20 70 A30 12 0 0 0 80 70 L80 40" fill="currentColor" opacity="0.5"/>
    <ellipse cx="50" cy="40" rx="20" ry="8" fill="white" opacity="0.3"/>
  </svg>
);

const Growth01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <path d="M25 70 Q40 60 45 40 T75 25" stroke="currentColor" strokeWidth="6" strokeLinecap="round" fill="none" opacity="0.9"/>
    <polygon points="75,25 60,25 75,40" fill="currentColor" opacity="0.9"/>
    <path d="M45 40 Q30 45 35 30 Q50 30 45 40" fill="currentColor" opacity="0.7"/>
    <path d="M55 55 Q70 50 65 65 Q50 65 55 55" fill="currentColor" opacity="0.7"/>
  </svg>
);

const Family01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    {/* Father */}
    <circle cx="35" cy="30" r="12" fill="currentColor" opacity="0.9"/>
    <path d="M15 75 C15 55 55 55 55 75" fill="currentColor" opacity="0.8"/>
    {/* Mother */}
    <circle cx="65" cy="35" r="10" fill="currentColor" opacity="0.9"/>
    <path d="M50 75 C50 60 80 60 80 75" fill="currentColor" opacity="0.7"/>
    {/* Child */}
    <circle cx="50" cy="55" r="8" fill="currentColor" opacity="0.9"/>
    <path d="M40 75 C40 65 60 65 60 75" fill="currentColor" opacity="0.9"/>
  </svg>
);

const Advisor01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="25" r="15" fill="currentColor" opacity="0.9"/>
    <path d="M25 80 C25 50 75 50 75 80" fill="currentColor" opacity="0.8"/>
    <polygon points="50,55 45,45 55,45" fill="white" opacity="0.8"/>
    <rect x="48" y="55" width="4" height="20" fill="white" opacity="0.8"/>
    <rect x="65" y="60" width="20" height="15" rx="2" fill="currentColor" opacity="0.9"/>
    <rect x="70" y="57" width="10" height="3" fill="currentColor" opacity="0.9"/>
  </svg>
);

const FamilyMother: React.FC<AssetComponentProps> = ({ size = 120, color = 'currentColor', className }) => {
  const width = size / 2;
  return (
    <svg viewBox="0 0 60 120" width={width} height={size} className={className} style={{ color }}>
      <circle cx="30" cy="20" r="12" fill="currentColor"/>
      <path d="M30 35 L15 70 L45 70 Z" fill="currentColor" opacity="0.8"/>
      <rect x="12" y="38" width="10" height="30" rx="5" fill="currentColor" opacity="0.7"/>
      <rect x="38" y="38" width="10" height="30" rx="5" fill="currentColor" opacity="0.7"/>
      <rect x="20" y="70" width="8" height="30" rx="4" fill="currentColor" opacity="0.6"/>
      <rect x="32" y="70" width="8" height="30" rx="4" fill="currentColor" opacity="0.6"/>
    </svg>
  );
};

const FamilyChild: React.FC<AssetComponentProps> = ({ size = 80, color = 'currentColor', className }) => {
  const width = size / 2;
  return (
    <svg viewBox="0 0 60 120" width={width} height={size} className={className} style={{ color }}>
      <circle cx="30" cy="25" r="10" fill="currentColor"/>
      <rect x="20" y="40" width="20" height="30" rx="5" fill="currentColor" opacity="0.8"/>
      <rect x="14" y="40" width="8" height="25" rx="4" fill="currentColor" opacity="0.7"/>
      <rect x="38" y="40" width="8" height="25" rx="4" fill="currentColor" opacity="0.7"/>
      <rect x="22" y="70" width="8" height="25" rx="4" fill="currentColor" opacity="0.6"/>
      <rect x="30" y="70" width="8" height="25" rx="4" fill="currentColor" opacity="0.6"/>
    </svg>
  );
};

// NEW PEDAGOGICAL ASSETS
const Lightbulb01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <path d="M35 45 C35 30 65 30 65 45 C65 55 58 60 55 70 L45 70 C42 60 35 55 35 45 Z" fill="currentColor" opacity="0.9"/>
    <rect x="42" y="72" width="16" height="4" rx="2" fill="currentColor" opacity="0.7"/>
    <rect x="42" y="78" width="16" height="4" rx="2" fill="currentColor" opacity="0.7"/>
    <path d="M46 84 L54 84 L52 88 L48 88 Z" fill="currentColor" opacity="0.9"/>
    <path d="M50 20 L50 15 M30 30 L25 25 M70 30 L75 25" stroke="currentColor" strokeWidth="4" strokeLinecap="round" opacity="0.7"/>
  </svg>
);

const Target01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="45" fill="currentColor" opacity="0.15"/>
    <circle cx="50" cy="50" r="35" fill="currentColor" opacity="0.4"/>
    <circle cx="50" cy="50" r="25" fill="currentColor" opacity="0.6"/>
    <circle cx="50" cy="50" r="15" fill="currentColor" opacity="0.9"/>
    <path d="M50 50 L85 15" stroke="currentColor" strokeWidth="4" strokeLinecap="round" opacity="0.9"/>
    <polygon points="85,15 75,15 85,25" fill="currentColor" opacity="0.9"/>
  </svg>
);

const Handshake01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <path d="M25 60 L45 60 C50 60 55 55 55 50 L65 40 L75 50 L55 70 C50 75 45 75 40 75 L25 75 Z" fill="currentColor" opacity="0.9"/>
    <path d="M75 40 L55 40 C50 40 45 45 45 50 L35 60 L25 50 L45 30 C50 25 55 25 60 25 L75 25 Z" fill="currentColor" opacity="0.7"/>
  </svg>
);

const Clock01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <circle cx="50" cy="50" r="35" fill="currentColor" opacity="0.9"/>
    <circle cx="50" cy="50" r="30" fill="white" opacity="0.9"/>
    <path d="M50 25 L50 50 L65 50" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" opacity="0.9"/>
    <circle cx="50" cy="50" r="4" fill="currentColor"/>
  </svg>
);

const Piggybank01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="40" fill="currentColor" opacity="0.15"/>
    <path d="M30 65 Q50 85 70 65 Q85 50 70 35 Q50 15 30 35 Q15 50 30 65 Z" fill="currentColor" opacity="0.9"/>
    <rect x="40" y="25" width="20" height="6" rx="3" fill="white" opacity="0.9"/>
    <circle cx="65" cy="45" r="4" fill="white"/>
    <path d="M30 70 L30 80 M70 70 L70 80" stroke="currentColor" strokeWidth="8" strokeLinecap="round" opacity="0.9"/>
    <path d="M25 45 Q15 40 20 30" stroke="currentColor" strokeWidth="4" strokeLinecap="round" fill="none" opacity="0.9"/>
  </svg>
);

const Trophy01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <path d="M30 20 L70 20 L65 50 Q50 70 35 50 Z" fill="currentColor" opacity="0.9"/>
    <rect x="45" y="60" width="10" height="15" fill="currentColor" opacity="0.7"/>
    <rect x="35" y="75" width="30" height="10" rx="3" fill="currentColor" opacity="0.9"/>
    <path d="M30 30 C20 30 20 45 32 45" stroke="currentColor" strokeWidth="4" fill="none" opacity="0.7"/>
    <path d="M70 30 C80 30 80 45 68 45" stroke="currentColor" strokeWidth="4" fill="none" opacity="0.7"/>
  </svg>
);

const Checklist01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="25" y="20" width="50" height="65" rx="4" fill="currentColor" opacity="0.9"/>
    <rect x="40" y="15" width="20" height="10" rx="2" fill="currentColor" opacity="0.7"/>
    <path d="M35 40 L45 50 L65 30" stroke="white" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
    <path d="M35 60 L45 70 L65 50" stroke="white" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
  </svg>
);

const GraphUp01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="20" y="20" width="60" height="60" fill="currentColor" opacity="0.15"/>
    <path d="M25 75 L45 55 L60 65 L80 30" stroke="currentColor" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" fill="none" opacity="0.9"/>
    <polygon points="80,30 70,30 80,40" fill="currentColor" opacity="0.9"/>
    <circle cx="25" cy="75" r="4" fill="currentColor"/>
    <circle cx="45" cy="55" r="4" fill="currentColor"/>
    <circle cx="60" cy="65" r="4" fill="currentColor"/>
  </svg>
);

const Lock01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <rect x="30" y="45" width="40" height="35" rx="4" fill="currentColor" opacity="0.9"/>
    <path d="M35 45 L35 35 C35 25 65 25 65 35 L65 45" stroke="currentColor" strokeWidth="6" fill="none" opacity="0.7"/>
    <circle cx="50" cy="58" r="5" fill="white"/>
    <rect x="48" y="58" width="4" height="12" fill="white"/>
  </svg>
);

const Star01: React.FC<AssetComponentProps> = ({ size = 100, color = 'currentColor', className }) => (
  <svg viewBox="0 0 100 100" width={size} height={size} className={className} style={{ color }}>
    <circle cx="50" cy="50" r="45" fill="currentColor" opacity="0.15"/>
    <polygon points="50,15 61,37 85,41 68,58 72,82 50,71 28,82 32,58 15,41 39,37" fill="currentColor" opacity="0.9"/>
  </svg>
);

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
  
  hospital_01: Hospital01,
  calendar_01: Calendar01,
  education_01: Education01,
  retirement_01: Retirement01,
  document_01: Document01,
  car_01: Car01,
  calculator_01: Calculator01,
  chart_01: Chart01,
  heart_01: Heart01,
  umbrella_01: Umbrella01,
  coin_01: Coin01,
  growth_01: Growth01,
  family_01: Family01,
  advisor_01: Advisor01,
  family_mother: FamilyMother,
  family_child: FamilyChild,

  lightbulb_01: Lightbulb01,
  target_01: Target01,
  handshake_01: Handshake01,
  clock_01: Clock01,
  piggybank_01: Piggybank01,
  trophy_01: Trophy01,
  checklist_01: Checklist01,
  graph_up_01: GraphUp01,
  lock_01: Lock01,
  star_01: Star01,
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
