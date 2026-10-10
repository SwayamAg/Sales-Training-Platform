import React from 'react'
import { Composition } from 'remotion'
import { ProjectRenderer } from '../engine/renderer'
import type { AnimationProject } from '../schemas'

export const defaultProject: AnimationProject = {
  version: '1.0',
  project: {
    id: 'why_life_insurance',
    title: 'Why Life Insurance Matters',
    width: 1920,
    height: 1080,
    fps: 30,
    description: 'Educational explainer for life insurance advisors and salespeople',
  },
  theme: {
    name: 'insurance_training',
  },
  assets: {
    family_01: { type: 'illustration', category: 'customer', version: '1.0', description: 'Family silhouette' },
    shield_01: { type: 'icon', category: 'protection', version: '1.0', description: 'Protection shield' },
    money_01: { type: 'icon', category: 'financial', version: '1.0', description: 'Money bag' },
    risk_01: { type: 'icon', category: 'generic', version: '1.0', description: 'Risk warning' },
    advisor_01: { type: 'illustration', category: 'sales_advisor', version: '1.0', description: 'Sales advisor' },
  },
  narration: {
    segments: [
      { id: 'n1', text: 'Who depends on your income every single day?', start: 0, duration: 4 },
      { id: 'n2', text: 'Let us see the long term dependency your family faces.', start: 10, duration: 5 },
      { id: 'n3', text: 'Life insurance acts as an impenetrable shield.', start: 22, duration: 4 },
    ],
  },
  scenes: [
    {
      id: 'scene_01_intro',
      duration: 10,
      background: { type: 'solid' },
      elements: [
        { id: 'main_title', type: 'text', text: 'Who Depends on You?', style: 'title', position: 'top_center', layer: 4 },
        { id: 'family_img', type: 'illustration', asset: 'family_01', position: 'center', layer: 2 },
        { id: 'sub_text', type: 'text', text: 'Your family depends on continuous financial support.', style: 'subtitle', position: 'bottom_center', layer: 4 },
      ],
      animations: [
        { target: 'family_img', action: 'fadeIn', start: 0.2, duration: 0.8, easing: 'easeOut' },
        { target: 'family_img', action: 'scale', start: 0.2, duration: 0.8, from: 0.6, to: 1, easing: 'spring' },
        { target: 'main_title', action: 'fadeIn', start: 1.0, duration: 0.7, easing: 'easeOut' },
        { target: 'sub_text', action: 'fadeIn', start: 2.0, duration: 0.7, easing: 'easeOut' },
        { target: 'family_img', action: 'pulse', start: 5.0, duration: 2.5, easing: 'easeInOut' },
      ],
      transition: { type: 'fade', duration: 0.5 },
    },
    {
      id: 'scene_02_dependency',
      duration: 12,
      background: { type: 'solid' },
      elements: [
        { id: 'dep_title', type: 'text', text: 'The Income Dependency Equation', style: 'title', position: 'top_center', layer: 4 },
        { id: 'income_metric', type: 'metric', value: 1200000, prefix: '₹', label: 'Annual Income', sublabel: 'Take home salary', position: 'center_left', layer: 3 },
        { id: 'years_metric', type: 'metric', value: 15, label: 'Years to Retirement', sublabel: 'Critical working years', position: 'center_right', layer: 3 },
        { id: 'dep_callout', type: 'callout', text: 'Over 15 years, this equals ₹1.8 Crore of required family support!', variant: 'warning', position: 'bottom_center', layer: 4 },
      ],
      animations: [
        { target: 'dep_title', action: 'fadeIn', start: 0, duration: 0.7, easing: 'easeOut' },
        { target: 'income_metric', action: 'fadeIn', start: 0.6, duration: 0.6, easing: 'easeOut' },
        { target: 'income_metric', action: 'counter', start: 0.8, duration: 2.0, from: 0, to: 1200000, easing: 'easeOut' },
        { target: 'years_metric', action: 'fadeIn', start: 1.8, duration: 0.6, easing: 'easeOut' },
        { target: 'years_metric', action: 'counter', start: 2.0, duration: 1.5, from: 0, to: 15, easing: 'easeOut' },
        { target: 'dep_callout', action: 'fadeIn', start: 4.5, duration: 0.8, easing: 'easeOut' },
        { target: 'dep_callout', action: 'pulse', start: 7.0, duration: 2.0, easing: 'easeInOut' },
      ],
      camera: {
        keyframes: [
          { x: 0, y: 0, zoom: 1, time: 0 },
          { x: 0, y: 0, zoom: 1.05, time: 10, easing: 'smooth' },
        ],
      },
      transition: { type: 'slide', direction: 'left', duration: 0.6 },
    },
    {
      id: 'scene_03_gap',
      duration: 14,
      background: { type: 'solid' },
      elements: [
        { id: 'gap_title', type: 'text', text: 'Protection Need Calculation', style: 'title', position: 'top_center', layer: 4 },
        {
          id: 'calc_breakdown',
          type: 'calculation',
          position: 'center',
          layer: 3,
          lines: [
            { id: 'l1', label: '15 Years Income Dependency', value: 18000000, prefix: '₹' },
            { id: 'l2', label: 'Existing Savings & Investments', value: 3000000, prefix: '₹', operator: '-' },
            { id: 'l3', label: 'Home Loan & Liabilities', value: 4000000, prefix: '₹', operator: '+' },
            { id: 'l4', label: 'Required Protection Gap', value: 19000000, prefix: '₹', operator: '=', highlighted: true, isResult: true },
          ],
        },
      ],
      animations: [
        { target: 'gap_title', action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
        { target: 'calc_breakdown', action: 'fadeIn', start: 0.8, duration: 0.6, easing: 'easeOut' },
      ],
      transition: { type: 'fade', duration: 0.5 },
    },
    {
      id: 'scene_04_protection',
      duration: 12,
      background: { type: 'solid' },
      elements: [
        { id: 'prot_title', type: 'text', text: 'The Solution: Comprehensive Term Cover', style: 'title', position: 'top_center', layer: 4 },
        { id: 'shield_icon', type: 'shield', label: 'Fully Covered', covered: true, position: 'center', layer: 2 },
        { id: 'sum_assured', type: 'metric', value: 20000000, prefix: '₹', label: 'Guaranteed Sum Assured', sublabel: 'Lump sum claim payout', position: 'center_right', layer: 3 },
        { id: 'solution_tip', type: 'callout', text: 'Less than ₹1,200/month guarantees full financial security for your loved ones.', variant: 'success', position: 'bottom_center', layer: 4 },
      ],
      animations: [
        { target: 'prot_title', action: 'fadeIn', start: 0, duration: 0.7, easing: 'easeOut' },
        { target: 'shield_icon', action: 'scale', start: 0.5, duration: 0.8, from: 0.2, to: 1, easing: 'spring' },
        { target: 'sum_assured', action: 'fadeIn', start: 1.5, duration: 0.8, easing: 'easeOut' },
        { target: 'sum_assured', action: 'counter', start: 1.8, duration: 2.2, from: 0, to: 20000000, easing: 'easeOut' },
        { target: 'solution_tip', action: 'fadeIn', start: 4.0, duration: 0.8, easing: 'easeOut' },
        { target: 'shield_icon', action: 'pulse', start: 6.0, duration: 2.5, easing: 'easeInOut' },
      ],
    },
  ],
}

function framesFor(project: AnimationProject): number {
  const fps = project.project.fps || 30
  const totalSeconds = project.scenes.reduce((sum, s) => sum + s.duration, 0)
  return Math.max(30, Math.round(totalSeconds * fps))
}

// Size, fps and length come from the project being rendered (--props), not from the default project
const metadataFromProps = ({ props }: { props: { project: AnimationProject; debug: boolean } }) => ({
  durationInFrames: framesFor(props.project),
  fps: props.project.project.fps || 30,
  width: props.project.project.width,
  height: props.project.project.height,
})

export function RemotionRoot(): JSX.Element {
  const fps = defaultProject.project.fps || 30
  const durationInFrames = framesFor(defaultProject)

  return (
    <>
      <Composition
        id="AnimationProject"
        component={ProjectRenderer}
        durationInFrames={durationInFrames}
        fps={fps}
        width={defaultProject.project.width}
        height={defaultProject.project.height}
        defaultProps={{ project: defaultProject, debug: false }}
        calculateMetadata={metadataFromProps}
      />
      <Composition
        id="AnimationProjectDebug"
        component={ProjectRenderer}
        durationInFrames={durationInFrames}
        fps={fps}
        width={defaultProject.project.width}
        height={defaultProject.project.height}
        defaultProps={{ project: defaultProject, debug: true }}
        calculateMetadata={metadataFromProps}
      />
    </>
  )
}
