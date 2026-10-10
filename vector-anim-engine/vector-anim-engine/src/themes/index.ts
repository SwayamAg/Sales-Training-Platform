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

const builtInThemes: Record<string, Theme> = {
  'insurance_training': insuranceTrainingTheme
};

export function resolveTheme(project: AnimationProject): Theme {
  if (project.theme && 'name' in project.theme && builtInThemes[project.theme.name]) {
    return builtInThemes[project.theme.name];
  }
  if (project.theme && 'colors' in project.theme) {
    return project.theme as Theme;
  }
  return insuranceTrainingTheme;
}

export const ThemeContext = createContext<Theme>(insuranceTrainingTheme);

export function useTheme() {
  return useContext(ThemeContext);
}
