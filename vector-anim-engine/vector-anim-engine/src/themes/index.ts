import { Theme, AnimationProject } from '../schemas';
import React, { createContext, useContext } from 'react';

export const insuranceTrainingTheme: Theme = {
  name: 'insurance_training',
  colors: {
    background: '#0B1020',
    surface: '#151B2E',
    primary: '#4F8CFF',
    secondary: '#56D6A0',
    accent: '#FFC857',
    danger: '#FF6B6B',
    text: '#FFFFFF',
    mutedText: '#AAB4CC',
    success: '#56D6A0',
    warning: '#FFC857',
    cardBg: '#1A2236',
    border: '#2A3555'
  },
  typography: {
    heading: 'Inter, system-ui, sans-serif',
    body: 'Inter, system-ui, sans-serif',
    number: 'Inter, system-ui, sans-serif'
  },
  radius: 16,
  spacing: 24
};

export const insuranceProfessionalTheme: Theme = {
  name: 'insurance_professional',
  colors: {
    background: '#080E1E',
    surface: '#111827',
    primary: '#3B82F6',
    secondary: '#10B981',
    accent: '#F59E0B',
    danger: '#EF4444',
    text: '#F9FAFB',
    mutedText: '#9CA3AF',
    success: '#10B981',
    warning: '#F59E0B',
    cardBg: '#1F2937',
    border: '#374151',
    cardGlow: 'rgba(59, 130, 246, 0.08)',
    surfaceHover: '#1E293B',
    gradientStart: '#0F172A',
    gradientEnd: '#1E293B',
    accentSoft: 'rgba(245, 158, 11, 0.15)'
  },
  typography: {
    heading: 'Inter, system-ui, sans-serif',
    body: 'Inter, system-ui, sans-serif',
    number: 'Inter, system-ui, sans-serif'
  },
  radius: 16,
  spacing: 24
};

const builtInThemes: Record<string, Theme> = {
  'insurance_training': insuranceTrainingTheme,
  'insurance_professional': insuranceProfessionalTheme
};

export function resolveTheme(project: AnimationProject): Theme {
  if (project.theme && 'name' in project.theme && builtInThemes[project.theme.name]) {
    return builtInThemes[project.theme.name];
  }
  if (project.theme && 'colors' in project.theme) {
    return project.theme as Theme;
  }
  return insuranceProfessionalTheme;
}

export const ThemeContext = createContext<Theme>(insuranceProfessionalTheme);

export function useTheme() {
  return useContext(ThemeContext);
}
