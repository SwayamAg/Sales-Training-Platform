import { BUILT_IN_ASSETS } from '../assets/registry'

export const componentCatalog = {
  version: '1.0',
  description: 'Constrained educational visual primitives for life insurance training videos',
  components: [
    {
      type: 'text',
      description: 'Educational headline, subtitle, or highlighted key phrase',
      props: {
        text: { type: 'string', required: true, maxLength: 60, description: 'Short readable text' },
        style: { type: 'enum', values: ['title', 'subtitle', 'body', 'caption', 'label', 'highlight'], default: 'body' },
      },
      example: { id: 'title_01', type: 'text', text: 'Who Depends on Your Income?', style: 'title', position: 'top_center' },
    },
    {
      type: 'metric',
      description: 'Large emphasized financial figure with label and sublabel',
      props: {
        value: { type: 'number', required: true },
        prefix: { type: 'string', example: '₹' },
        suffix: { type: 'string', example: ' Cr' },
        label: { type: 'string', required: true },
        sublabel: { type: 'string' },
      },
      example: { id: 'income_m', type: 'metric', value: 1200000, prefix: '₹', label: 'Annual Income', sublabel: 'Take-home salary' },
    },
    {
      type: 'calculation',
      description: 'Animated step-by-step arithmetic breakdown for insurance gap analysis',
      props: {
        lines: {
          type: 'array',
          items: {
            id: 'string',
            label: 'string',
            value: 'number',
            prefix: 'string',
            operator: '+ | - | × | ÷ | =',
            highlighted: 'boolean',
            isResult: 'boolean',
          },
        },
      },
      example: {
        id: 'calc_01',
        type: 'calculation',
        lines: [
          { id: 'l1', label: 'Annual Income', value: 1000000, prefix: '₹' },
          { id: 'l2', label: 'Years', value: 10, operator: '×' },
          { id: 'l3', label: 'Gross Need', value: 10000000, prefix: '₹', operator: '=' },
          { id: 'l4', label: 'Savings', value: 2000000, prefix: '₹', operator: '-' },
          { id: 'l5', label: 'Protection Gap', value: 8000000, prefix: '₹', operator: '=', highlighted: true, isResult: true },
        ],
      },
    },
    {
      type: 'comparison',
      description: 'Side-by-side policy feature cards',
      props: {
        title: { type: 'string' },
        items: {
          type: 'array',
          items: {
            label: 'string',
            value: 'string | number',
            highlighted: 'boolean',
            features: 'Array<{ text: string, present: boolean }>',
          },
        },
      },
      example: {
        id: 'comp_01',
        type: 'comparison',
        items: [
          { label: 'Term Insurance', value: 'Pure Cover', highlighted: true, features: [{ text: 'High Sum Assured', present: true }] },
          { label: 'Endowment Plan', value: 'Savings', highlighted: false, features: [{ text: 'Maturity Return', present: true }] },
        ],
      },
    },
    {
      type: 'callout',
      description: 'Highlighted insight or objection response box with color accent',
      props: {
        text: { type: 'string', required: true, maxLength: 200 },
        variant: { type: 'enum', values: ['info', 'warning', 'success', 'danger'], default: 'info' },
      },
      example: { id: 'callout_01', type: 'callout', text: 'Less than ₹40/day protects your family.', variant: 'success' },
    },
    {
      type: 'question',
      description: 'Advisor inquiry with optional revealable customer answer',
      props: {
        question: { type: 'string', required: true },
        answer: { type: 'string' },
      },
      example: { id: 'q_01', type: 'question', question: 'What happens if your income stops today?', answer: 'Family faces immediate hardship.' },
    },
    {
      type: 'chart',
      description: 'Animated statistical or comparative charts',
      props: {
        chartType: { type: 'enum', values: ['bar', 'line', 'donut', 'progress', 'comparison'], required: true },
        data: { type: 'object', required: true },
        title: { type: 'string' },
      },
      example: {
        id: 'chart_01',
        type: 'chart',
        chartType: 'bar',
        title: 'Income vs Protection Gap',
        data: { datasets: [{ data: [{ label: 'Income', value: 10 }, { label: 'Gap', value: 80 }] }] },
      },
    },
    {
      type: 'timeline',
      description: 'Life stages or policy milestones visualization',
      props: {
        events: { type: 'array', items: { label: 'string', time: 'string', description: 'string' } },
      },
      example: {
        id: 'tl_01',
        type: 'timeline',
        events: [
          { label: 'Marriage', time: 'Age 28' },
          { label: 'First Child', time: 'Age 31' },
          { label: 'Retirement', time: 'Age 60' },
        ],
      },
    },
    {
      type: 'process',
      description: 'Multi-step claim or sales procedure flow',
      props: {
        steps: { type: 'array', items: { id: 'string', label: 'string', status: 'pending | active | complete' } },
      },
      example: {
        id: 'proc_01',
        type: 'process',
        steps: [
          { id: 'p1', label: 'Fact Find', status: 'complete' },
          { id: 'p2', label: 'Need Analysis', status: 'active' },
          { id: 'p3', label: 'Recommendation', status: 'pending' },
        ],
      },
    },
    {
      type: 'shield',
      description: 'Protection coverage status icon',
      props: {
        label: { type: 'string' },
        covered: { type: 'boolean', default: true },
      },
      example: { id: 'shield_01', type: 'shield', label: 'Fully Protected', covered: true },
    },
    {
      type: 'customer',
      description: 'Client profile silhouette representation',
      props: {
        name: { type: 'string' },
        age: { type: 'number' },
        role: { type: 'enum', values: ['father', 'mother', 'child', 'advisor', 'family'] },
      },
      example: { id: 'cust_01', type: 'customer', name: 'Raj Sharma', age: 35, role: 'father' },
    },
    {
      type: 'financialGap',
      description: 'Horizontal stacked visual of income, assets, and liability gap',
      props: {
        income: { type: 'number' },
        assets: { type: 'number' },
        liabilities: { type: 'number' },
        result: { type: 'number' },
      },
      example: { id: 'gap_bar', type: 'financialGap', income: 10000000, assets: 2000000, liabilities: 3000000 },
    },
  ],
}

export const animationCatalog = {
  version: '1.0',
  description: 'Deterministic motion vocabulary for educational pacing',
  actions: [
    { action: 'fadeIn', description: 'Fade in from transparent', params: { from: 0, to: 1 } },
    { action: 'fadeOut', description: 'Fade out to transparent', params: { from: 1, to: 0 } },
    { action: 'scale', description: 'Grow or shrink element', params: { from: 'number', to: 'number' } },
    { action: 'pulse', description: 'Subtle attention-grabbing heartbeat scale', params: { intensity: 0.05 } },
    { action: 'shake', description: 'Horizontal oscillation for danger or objection emphasis', params: {} },
    { action: 'counter', description: 'Animated numeric counter from initial value to final value', params: { from: 'number', to: 'number' } },
    { action: 'draw', description: 'Progressive stroke reveal for arrows, lines, and borders', params: {} },
    { action: 'cameraZoom', description: 'Smooth camera zoom focused on key insight', params: { zoom: 'number (e.g. 1.1)' } },
    { action: 'cameraPan', description: 'Pan camera across semantic regions', params: { from: 'SemanticPosition', to: 'SemanticPosition' } },
  ],
  easings: ['linear', 'easeIn', 'easeOut', 'easeInOut', 'spring', 'smooth'],
}

export const assetCatalog = {
  version: '1.0',
  assets: Object.entries(BUILT_IN_ASSETS).map(([id, def]) => ({ id, ...def })),
}

export const templateCatalog = {
  version: '1.0',
  templates: [
    { name: 'ConceptIntroScene', description: 'Title + icon/illustration + subtitle', requiredProps: ['title'] },
    { name: 'ComparisonScene', description: 'Side-by-side policy cards', requiredProps: ['title', 'items'] },
    { name: 'CalculationScene', description: 'Step-by-step arithmetic lines', requiredProps: ['lines'] },
    { name: 'CustomerScenarioScene', description: 'Client profile, situation, and recommendation', requiredProps: ['name'] },
    { name: 'ObjectionScene', description: 'Customer objection + Advisor rebuttal', requiredProps: ['objection', 'response'] },
    { name: 'ProtectionGapScene', description: 'Automated protection gap arithmetic', requiredProps: ['income', 'years'] },
    { name: 'SummaryScene', description: 'Key takeaway points', requiredProps: ['points'] },
  ],
}

export const positionCatalog = [
  'top', 'top_left', 'top_center', 'top_right',
  'center_left', 'center', 'center_right',
  'bottom_left', 'bottom_center', 'bottom_right',
]

export const validationRules = {
  maxElementsPerScene: 15,
  maxAnimationsPerScene: 30,
  minSceneDurationSeconds: 1,
  textLimits: {
    title: 60,
    subtitle: 120,
    body: 300,
    callout: 200,
  },
  guidelines: [
    'Never generate raw SVG code; only produce constrained JSON DSL.',
    'Always reference registered asset IDs.',
    'Ensure all animation targets match element IDs.',
    'All animation start + duration must stay within scene duration.',
  ],
}

export function getCatalogForLLM(): string {
  return JSON.stringify(
    {
      instructions: 'Constrained JSON specification for the Life Insurance Vector Animation Engine.',
      componentCatalog,
      animationCatalog,
      assetCatalog,
      templateCatalog,
      positionCatalog,
      validationRules,
    },
    null,
    2
  )
}
