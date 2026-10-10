import type { Scene, ComparisonItem, CalculationLine, Element, Animation } from '../schemas'

export type ConceptIntroData = {
  id?: string
  duration?: number
  title: string
  subtitle?: string
  icon?: string
  asset?: string
}

export function ConceptIntroTemplate(data: ConceptIntroData): Scene {
  const id = data.id || 'concept_intro'
  const duration = data.duration || 10
  const elements: Element[] = [
    {
      id: `${id}_title`,
      type: 'text',
      text: data.title,
      style: 'title',
      position: 'top_center',
      layer: 4,
    },
  ]

  if (data.icon) {
    elements.push({
      id: `${id}_icon`,
      type: 'icon',
      icon: data.icon,
      size: 160,
      position: 'center',
      layer: 2,
    })
  } else if (data.asset) {
    elements.push({
      id: `${id}_asset`,
      type: 'illustration',
      asset: data.asset,
      position: 'center',
      layer: 2,
    })
  }

  if (data.subtitle) {
    elements.push({
      id: `${id}_subtitle`,
      type: 'text',
      text: data.subtitle,
      style: 'subtitle',
      position: 'bottom_center',
      layer: 4,
    })
  }

  const animations: Animation[] = [
    { target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
  ]

  const visualId = data.icon ? `${id}_icon` : data.asset ? `${id}_asset` : null
  if (visualId) {
    animations.push(
      { target: visualId, action: 'fadeIn', start: 0.6, duration: 0.8, easing: 'easeOut' },
      { target: visualId, action: 'scale', start: 0.6, duration: 0.8, from: 0.5, to: 1, easing: 'spring' },
      { target: visualId, action: 'pulse', start: 3.5, duration: 2, easing: 'easeInOut' }
    )
  }

  if (data.subtitle) {
    animations.push({
      target: `${id}_subtitle`,
      action: 'fadeIn',
      start: 1.5,
      duration: 0.8,
      easing: 'easeOut',
    })
  }

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    transition: { type: 'fade', duration: 0.5 },
  }
}

export type ComparisonData = {
  id?: string
  duration?: number
  title: string
  items: ComparisonItem[]
}

export function ComparisonTemplate(data: ComparisonData): Scene {
  const id = data.id || 'comparison_scene'
  const duration = data.duration || 12

  const elements: Element[] = [
    {
      id: `${id}_title`,
      type: 'text',
      text: data.title,
      style: 'title',
      position: 'top_center',
      layer: 4,
    },
    {
      id: `${id}_comp`,
      type: 'comparison',
      items: data.items,
      position: 'center',
      layer: 3,
    },
  ]

  const animations: Animation[] = [
    { target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
    { target: `${id}_comp`, action: 'fadeIn', start: 0.6, duration: 0.8, easing: 'easeOut' },
  ]

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    transition: { type: 'slide', direction: 'left', duration: 0.5 },
  }
}

export type CalculationData = {
  id?: string
  duration?: number
  title?: string
  lines: CalculationLine[]
}

export function CalculationTemplate(data: CalculationData): Scene {
  const id = data.id || 'calc_scene'
  const duration = data.duration || 15

  const elements: Element[] = []
  const animations: Animation[] = []

  if (data.title) {
    elements.push({
      id: `${id}_title`,
      type: 'text',
      text: data.title,
      style: 'title',
      position: 'top_center',
      layer: 4,
    })
    animations.push({ target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' })
  }

  elements.push({
    id: `${id}_calc`,
    type: 'calculation',
    lines: data.lines,
    position: 'center',
    layer: 3,
  })
  animations.push({ target: `${id}_calc`, action: 'fadeIn', start: 0.6, duration: 0.8, easing: 'easeOut' })

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    camera: {
      keyframes: [
        { x: 0, y: 0, zoom: 1, time: 0 },
        { x: 0, y: 0, zoom: 1.08, time: duration - 2, easing: 'smooth' },
      ],
    },
    transition: { type: 'fade', duration: 0.5 },
  }
}

export type CustomerScenarioData = {
  id?: string
  duration?: number
  name: string
  age?: number
  role?: 'father' | 'mother' | 'child' | 'advisor' | 'family'
  income?: number
  liabilities?: number
  situation?: string
  recommendation?: string
}

export function CustomerScenarioTemplate(data: CustomerScenarioData): Scene {
  const id = data.id || 'scenario_scene'
  const duration = data.duration || 14

  const elements: Element[] = [
    {
      id: `${id}_title`,
      type: 'text',
      text: `Customer Scenario: ${data.name}`,
      style: 'title',
      position: 'top_center',
      layer: 4,
    },
    {
      id: `${id}_customer`,
      type: 'customer',
      name: data.name,
      age: data.age,
      role: data.role || 'father',
      position: 'center_left',
      layer: 3,
    },
  ]

  const animations: Animation[] = [
    { target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
    { target: `${id}_customer`, action: 'fadeIn', start: 0.6, duration: 0.8, easing: 'easeOut' },
  ]

  if (data.situation) {
    elements.push({
      id: `${id}_situation`,
      type: 'callout',
      text: data.situation,
      variant: 'warning',
      position: 'center_right',
      layer: 3,
    })
    animations.push({ target: `${id}_situation`, action: 'fadeIn', start: 1.6, duration: 0.8, easing: 'easeOut' })
  }

  if (data.recommendation) {
    elements.push({
      id: `${id}_recommendation`,
      type: 'callout',
      text: data.recommendation,
      variant: 'success',
      position: 'bottom_center',
      layer: 4,
    })
    animations.push({ target: `${id}_recommendation`, action: 'fadeIn', start: 3.2, duration: 0.8, easing: 'easeOut' })
  }

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    transition: { type: 'slide', direction: 'left', duration: 0.5 },
  }
}

export type ObjectionData = {
  id?: string
  duration?: number
  objection: string
  response: string
  highlight?: string
}

export function ObjectionTemplate(data: ObjectionData): Scene {
  const id = data.id || 'objection_scene'
  const duration = data.duration || 14

  const elements: Element[] = [
    {
      id: `${id}_title`,
      type: 'text',
      text: 'Overcoming Common Objections',
      style: 'title',
      position: 'top_center',
      layer: 4,
    },
    {
      id: `${id}_objection`,
      type: 'callout',
      text: `Customer: "${data.objection}"`,
      variant: 'warning',
      position: 'center_left',
      layer: 3,
    },
    {
      id: `${id}_response`,
      type: 'callout',
      text: `Advisor: "${data.response}"`,
      variant: 'success',
      position: 'center_right',
      layer: 3,
    },
  ]

  const animations: Animation[] = [
    { target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
    { target: `${id}_objection`, action: 'fadeIn', start: 0.8, duration: 0.8, easing: 'easeOut' },
    { target: `${id}_objection`, action: 'shake', start: 2.2, duration: 0.5 },
    { target: `${id}_response`, action: 'fadeIn', start: 3.0, duration: 0.8, easing: 'easeOut' },
  ]

  if (data.highlight) {
    elements.push({
      id: `${id}_takeaway`,
      type: 'text',
      text: data.highlight,
      style: 'highlight',
      position: 'bottom_center',
      layer: 4,
    })
    animations.push({ target: `${id}_takeaway`, action: 'fadeIn', start: 5.5, duration: 0.8, easing: 'easeOut' })
  }

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    transition: { type: 'fade', duration: 0.5 },
  }
}

export type ProtectionGapData = {
  id?: string
  duration?: number
  income: number
  years: number
  assets?: number
  loans?: number
}

export function ProtectionGapTemplate(data: ProtectionGapData): Scene {
  const id = data.id || 'protection_gap_scene'
  const duration = data.duration || 16
  const dependency = data.income * data.years
  const assets = data.assets || 0
  const loans = data.loans || 0
  const gap = Math.max(0, dependency - assets + loans)

  const lines: CalculationLine[] = [
    { id: 'l1', label: 'Annual Income', value: data.income, prefix: '₹' },
    { id: 'l2', label: 'Years of Dependency', value: data.years, operator: '×' },
    { id: 'l3', label: 'Total Need', value: dependency, prefix: '₹', operator: '=' },
  ]

  if (assets > 0) {
    lines.push({ id: 'l4', label: 'Existing Savings & Assets', value: assets, prefix: '₹', operator: '-' })
  }
  if (loans > 0) {
    lines.push({ id: 'l5', label: 'Outstanding Liabilities', value: loans, prefix: '₹', operator: '+' })
  }

  lines.push({
    id: 'l_result',
    label: 'Required Coverage Gap',
    value: gap,
    prefix: '₹',
    operator: '=',
    highlighted: true,
    isResult: true,
  })

  return CalculationTemplate({
    id,
    duration,
    title: 'Protection Gap Need Analysis',
    lines,
  })
}

export type SummaryData = {
  id?: string
  duration?: number
  title?: string
  points: string[]
}

export function SummaryTemplate(data: SummaryData): Scene {
  const id = data.id || 'summary_scene'
  const duration = data.duration || 10

  const elements: Element[] = [
    {
      id: `${id}_title`,
      type: 'text',
      text: data.title || 'Summary & Key Takeaways',
      style: 'title',
      position: 'top_center',
      layer: 4,
    },
  ]

  const animations: Animation[] = [
    { target: `${id}_title`, action: 'fadeIn', start: 0, duration: 0.8, easing: 'easeOut' },
  ]

  const posList: ('center_left' | 'center' | 'center_right')[] = ['center_left', 'center', 'center_right']

  data.points.slice(0, 3).forEach((point, i) => {
    const ptId = `${id}_pt_${i + 1}`
    elements.push({
      id: ptId,
      type: 'callout',
      text: point,
      variant: 'success',
      position: posList[i] || 'center',
      layer: 3,
    })
    animations.push({
      target: ptId,
      action: 'fadeIn',
      start: 1 + i * 0.8,
      duration: 0.7,
      easing: 'easeOut',
    })
  })

  return {
    id,
    duration,
    background: { type: 'solid' },
    elements,
    animations,
    transition: { type: 'fade', duration: 0.5 },
  }
}

export function compileTemplate(scene: any): Scene {
  if (!scene.template) return scene

  const templateName = scene.template
  const data = scene.templateData || scene.data || {}
  data.id = data.id || scene.id
  if (scene.duration) data.duration = scene.duration

  switch (templateName) {
    case 'ConceptIntroScene':
    case 'ConceptIntroTemplate':
      return ConceptIntroTemplate(data)
    case 'ComparisonScene':
    case 'ComparisonTemplate':
      return ComparisonTemplate(data)
    case 'CalculationScene':
    case 'CalculationTemplate':
      return CalculationTemplate(data)
    case 'CustomerScenarioScene':
    case 'CustomerScenarioTemplate':
      return CustomerScenarioTemplate(data)
    case 'ObjectionScene':
    case 'ObjectionTemplate':
      return ObjectionTemplate(data)
    case 'ProtectionGapScene':
    case 'ProtectionGapTemplate':
      return ProtectionGapTemplate(data)
    case 'SummaryScene':
    case 'SummaryTemplate':
      return SummaryTemplate(data)
    default:
      return scene
  }
}
