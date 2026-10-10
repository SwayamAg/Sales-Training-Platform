const fs = require('fs');
const path = require('path');

const root = __dirname;

const dirs = [
  'src/engine/compiler',
  'src/engine/validator',
  'src/engine/timeline',
  'src/engine/renderer',
  'src/engine/camera',
  'src/engine/transitions',
  'src/components/Text',
  'src/components/Shape',
  'src/components/Arrow',
  'src/components/Icon',
  'src/components/Chart',
  'src/components/Number',
  'src/components/Callout',
  'src/components/Comparison',
  'src/components/Timeline',
  'src/components/Process',
  'src/components/Insurance',
  'src/animations',
  'src/assets/registry',
  'src/themes',
  'src/schemas',
  'src/templates',
  'src/catalog',
  'src/video',
  'examples',
  'output',
  'tests',
];

dirs.forEach(dir => {
  const fullPath = path.join(root, dir);
  fs.mkdirSync(fullPath, { recursive: true });
  const indexPath = path.join(fullPath, 'index.ts');
  if (!fs.existsSync(indexPath)) {
    fs.writeFileSync(indexPath, '// Placeholder\nexport {};\n');
  }
});

const pkgJson = {
  "name": "vector-anim-engine",
  "version": "1.0.0",
  "scripts": {
    "dev": "remotion preview",
    "render": "remotion render",
    "build": "tsc",
    "preview": "remotion preview",
    "test": "jest"
  },
  "dependencies": {
    "remotion": "^4.0.0",
    "@remotion/player": "^4.0.0",
    "@remotion/cli": "^4.0.0",
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "zod": "^3.22.0",
    "framer-motion": "^10.0.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0",
    "@types/react": "^18.2.0",
    "@types/react-dom": "^18.2.0",
    "ts-node": "^10.9.0"
  }
};
fs.writeFileSync(path.join(root, 'package.json'), JSON.stringify(pkgJson, null, 2));

const tsconfig = {
  "compilerOptions": {
    "target": "ES2020",
    "jsx": "react-jsx",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "strict": true,
    "baseUrl": ".",
    "paths": {
      "@engine/*": ["src/engine/*"],
      "@components/*": ["src/components/*"],
      "@animations/*": ["src/animations/*"],
      "@themes/*": ["src/themes/*"],
      "@schemas/*": ["src/schemas/*"],
      "@assets/*": ["src/assets/*"]
    }
  },
  "include": ["src/**/*", "examples/**/*", "tests/**/*"]
};
fs.writeFileSync(path.join(root, 'tsconfig.json'), JSON.stringify(tsconfig, null, 2));

const schemasContent = `import { z } from 'zod';

// Theme Schema
export const ColorPaletteSchema = z.record(z.string());
export const TypographySchema = z.object({
  heading: z.string(),
  body: z.string(),
  number: z.string()
});
export const ThemeSchema = z.object({
  name: z.string(),
  colors: ColorPaletteSchema,
  typography: TypographySchema,
  radius: z.number(),
  spacing: z.number()
});
export type ColorPalette = z.infer<typeof ColorPaletteSchema>;
export type Typography = z.infer<typeof TypographySchema>;
export type Theme = z.infer<typeof ThemeSchema>;

// Semantic Position Schema
export const SemanticPositionSchema = z.enum([
  'top', 'top_left', 'top_center', 'top_right',
  'center_left', 'center', 'center_right',
  'bottom_left', 'bottom_center', 'bottom_right'
]);
export const AnchorPointSchema = z.enum(['top', 'bottom', 'left', 'right', 'center', 'topLeft', 'topRight', 'bottomLeft', 'bottomRight']);
export const AnchorPositionSchema = z.object({
  anchor: z.string(),
  location: AnchorPointSchema,
  offset: z.object({ x: z.number().optional(), y: z.number().optional() }).optional()
});
export const PositionSchema = z.union([
  SemanticPositionSchema,
  AnchorPositionSchema,
  z.object({ x: z.number(), y: z.number() })
]);
export type SemanticPosition = z.infer<typeof SemanticPositionSchema>;
export type AnchorPoint = z.infer<typeof AnchorPointSchema>;
export type AnchorPosition = z.infer<typeof AnchorPositionSchema>;
export type Position = z.infer<typeof PositionSchema>;

// Asset Schema
export const AssetTypeSchema = z.enum(['illustration', 'icon', 'image', 'svg']);
export const AssetCategorySchema = z.enum(['customer', 'sales_advisor', 'protection', 'financial', 'property', 'health', 'education', 'generic']);
export const AssetDefinitionSchema = z.object({
  type: AssetTypeSchema,
  category: AssetCategorySchema,
  version: z.string(),
  description: z.string().optional()
});
export type AssetType = z.infer<typeof AssetTypeSchema>;
export type AssetCategory = z.infer<typeof AssetCategorySchema>;
export type AssetDefinition = z.infer<typeof AssetDefinitionSchema>;
export type AssetRegistry = Record<string, AssetDefinition>;

// Common Element properties
const BaseElementSchema = z.object({
  id: z.string(),
  position: PositionSchema.optional(),
  layer: z.number().min(0).max(7).optional(),
  visible: z.boolean().optional(),
  opacity: z.number().min(0).max(1).optional()
});

export const TextElementSchema = BaseElementSchema.extend({
  type: z.literal('text'),
  text: z.string(),
  style: z.enum(['title', 'subtitle', 'body', 'caption', 'label', 'highlight']).optional(),
  maxLength: z.number().optional()
});

export const RichTextElementSchema = BaseElementSchema.extend({
  type: z.literal('richText'),
  segments: z.array(z.object({ text: z.string(), bold: z.boolean().optional(), color: z.string().optional() }))
});

export const ShapeElementSchema = BaseElementSchema.extend({
  type: z.literal('shape'),
  shape: z.enum(['rectangle', 'circle', 'line', 'arrow']),
  width: z.number().optional(),
  height: z.number().optional(),
  color: z.string().optional(),
  strokeColor: z.string().optional(),
  strokeWidth: z.number().optional()
});

export const IconElementSchema = BaseElementSchema.extend({
  type: z.literal('icon'),
  icon: z.string(),
  size: z.number().optional(),
  color: z.string().optional()
});

export const IllustrationElementSchema = BaseElementSchema.extend({
  type: z.literal('illustration'),
  asset: z.string(),
  width: z.number().optional(),
  height: z.number().optional()
});

export const NumberElementSchema = BaseElementSchema.extend({
  type: z.literal('number'),
  value: z.number(),
  prefix: z.string().optional(),
  suffix: z.string().optional(),
  label: z.string().optional(),
  format: z.enum(['plain', 'lakh', 'crore', 'percent']).optional()
});

export const MetricElementSchema = BaseElementSchema.extend({
  type: z.literal('metric'),
  value: z.number(),
  prefix: z.string().optional(),
  suffix: z.string().optional(),
  label: z.string(),
  sublabel: z.string().optional()
});

export const CalloutElementSchema = BaseElementSchema.extend({
  type: z.literal('callout'),
  text: z.string(),
  variant: z.enum(['info', 'warning', 'success', 'danger']).optional(),
  maxLength: z.number().optional()
});

export const HighlightElementSchema = BaseElementSchema.extend({
  type: z.literal('highlight'),
  target: z.string(),
  color: z.string().optional(),
  style: z.enum(['box', 'underline', 'glow']).optional()
});

const ArrowPointSchema = z.union([
  z.object({ element: z.string(), anchor: AnchorPointSchema }),
  z.object({ x: z.number(), y: z.number() })
]);

export const ArrowElementSchema = BaseElementSchema.extend({
  type: z.literal('arrow'),
  from: ArrowPointSchema,
  to: ArrowPointSchema,
  style: z.enum(['solid', 'dashed', 'dotted']).optional(),
  color: z.string().optional(),
  label: z.string().optional()
});

export const ChartDataPointSchema = z.object({
  label: z.string(),
  value: z.number(),
  color: z.string().optional()
});

export const ChartDataSchema = z.object({
  labels: z.array(z.string()).optional(),
  datasets: z.array(z.object({
    label: z.string().optional(),
    data: z.union([z.array(ChartDataPointSchema), z.array(z.number())]),
    color: z.string().optional()
  }))
});

export const ChartElementSchema = BaseElementSchema.extend({
  type: z.literal('chart'),
  chartType: z.enum(['bar', 'line', 'donut', 'progress', 'comparison']),
  data: ChartDataSchema,
  width: z.number().optional(),
  height: z.number().optional(),
  title: z.string().optional(),
  animated: z.boolean().optional()
});

export const ComparisonItemSchema = z.object({
  label: z.string(),
  value: z.union([z.string(), z.number()]).optional(),
  features: z.array(z.object({ text: z.string(), present: z.boolean() })).optional(),
  highlighted: z.boolean().optional(),
  color: z.string().optional()
});

export const ComparisonElementSchema = BaseElementSchema.extend({
  type: z.literal('comparison'),
  items: z.array(ComparisonItemSchema),
  title: z.string().optional()
});

export const TimelineEventSchema = z.object({
  label: z.string(),
  time: z.string().optional(),
  description: z.string().optional(),
  icon: z.string().optional(),
  color: z.string().optional()
});

export const TimelineElementSchema = BaseElementSchema.extend({
  type: z.literal('timeline'),
  events: z.array(TimelineEventSchema),
  orientation: z.enum(['horizontal', 'vertical']).optional()
});

export const ProcessStepSchema = z.object({
  id: z.string(),
  label: z.string(),
  description: z.string().optional(),
  icon: z.string().optional(),
  status: z.enum(['pending', 'active', 'complete']).optional()
});

export const ProcessElementSchema = BaseElementSchema.extend({
  type: z.literal('process'),
  steps: z.array(ProcessStepSchema),
  orientation: z.enum(['horizontal', 'vertical']).optional()
});

export const CalculationLineSchema = z.object({
  id: z.string(),
  label: z.string(),
  value: z.number().optional(),
  prefix: z.string().optional(),
  suffix: z.string().optional(),
  operator: z.enum(['+', '-', '×', '÷', '=']).optional(),
  highlighted: z.boolean().optional(),
  isResult: z.boolean().optional()
});

export const CalculationElementSchema = BaseElementSchema.extend({
  type: z.literal('calculation'),
  lines: z.array(CalculationLineSchema),
  showTotal: z.boolean().optional()
});

export const QuestionElementSchema = BaseElementSchema.extend({
  type: z.literal('question'),
  question: z.string(),
  answer: z.string().optional()
});

export const ProgressBarElementSchema = BaseElementSchema.extend({
  type: z.literal('progressBar'),
  value: z.number(),
  max: z.number(),
  label: z.string().optional(),
  color: z.string().optional()
});

export const CustomerElementSchema = BaseElementSchema.extend({
  type: z.literal('customer'),
  name: z.string().optional(),
  age: z.number().optional(),
  role: z.enum(['father', 'mother', 'child', 'advisor', 'family']).optional(),
  asset: z.string().optional()
});

export const PolicyElementSchema = BaseElementSchema.extend({
  type: z.literal('policy'),
  policyType: z.enum(['term', 'wholeLife', 'endowment', 'ulip']).optional(),
  label: z.string().optional()
});

export const ProtectionShieldElementSchema = BaseElementSchema.extend({
  type: z.literal('shield'),
  label: z.string().optional(),
  covered: z.boolean().optional()
});

export const MoneyElementSchema = BaseElementSchema.extend({
  type: z.literal('money'),
  amount: z.number().optional(),
  label: z.string().optional(),
  currency: z.string().optional()
});

export const FinancialGapElementSchema = BaseElementSchema.extend({
  type: z.literal('financialGap'),
  income: z.number().optional(),
  assets: z.number().optional(),
  liabilities: z.number().optional(),
  result: z.number().optional()
});

export const ElementSchema = z.discriminatedUnion('type', [
  TextElementSchema, RichTextElementSchema, ShapeElementSchema, IconElementSchema,
  IllustrationElementSchema, NumberElementSchema, MetricElementSchema, CalloutElementSchema,
  HighlightElementSchema, ArrowElementSchema, ChartElementSchema, ComparisonElementSchema,
  TimelineElementSchema, ProcessElementSchema, CalculationElementSchema, QuestionElementSchema,
  ProgressBarElementSchema, CustomerElementSchema, PolicyElementSchema, ProtectionShieldElementSchema,
  MoneyElementSchema, FinancialGapElementSchema
]);

export type Element = z.infer<typeof ElementSchema>;
export type ChartData = z.infer<typeof ChartDataSchema>;
export type ChartDataPoint = z.infer<typeof ChartDataPointSchema>;
export type ComparisonItem = z.infer<typeof ComparisonItemSchema>;
export type TimelineEvent = z.infer<typeof TimelineEventSchema>;
export type ProcessStep = z.infer<typeof ProcessStepSchema>;
export type CalculationLine = z.infer<typeof CalculationLineSchema>;

// Animation Schema
export const EasingTypeSchema = z.enum(['linear', 'easeIn', 'easeOut', 'easeInOut', 'spring', 'smooth']);

export const AnimationTriggerSchema = z.discriminatedUnion('type', [
  z.object({ type: z.literal('time') }),
  z.object({ type: z.literal('word'), word: z.string() }),
  z.object({ type: z.literal('afterPrevious'), delay: z.number().optional() }),
  z.object({ type: z.literal('withPrevious'), delay: z.number().optional() })
]);

const BaseAnimationProps = {
  target: z.string(),
  start: z.number(),
  duration: z.number(),
  easing: EasingTypeSchema.optional(),
  trigger: AnimationTriggerSchema.optional()
};

export const FadeAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.enum(['fadeIn', 'fadeOut']),
  from: z.number().optional(),
  to: z.number().optional()
});

export const MoveAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('move'),
  from: PositionSchema.optional(),
  to: PositionSchema
});

export const ScaleAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('scale'),
  from: z.number().optional(),
  to: z.number()
});

export const RotateAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('rotate'),
  from: z.number().optional(),
  to: z.number(),
  unit: z.enum(['deg', 'rad']).optional()
});

export const CounterAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('counter'),
  from: z.number().optional(),
  to: z.number()
});

export const CameraZoomAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('cameraZoom'),
  target: z.string(),
  zoom: z.number()
});

export const CameraPanAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('cameraPan'),
  from: SemanticPositionSchema,
  to: SemanticPositionSchema
});

export const HighlightAnimationObjSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('highlight'),
  color: z.string().optional(),
  style: z.enum(['box', 'glow', 'underline']).optional()
});

export const PulseAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.literal('pulse'),
  intensity: z.number().optional()
});

export const GenericAnimationSchema = z.object({
  ...BaseAnimationProps,
  action: z.enum(['reveal', 'draw', 'shake', 'typeText'])
});

export const AnimationSchema = z.union([
  FadeAnimationSchema, MoveAnimationSchema, ScaleAnimationSchema, RotateAnimationSchema,
  CounterAnimationSchema, CameraZoomAnimationSchema, CameraPanAnimationSchema, HighlightAnimationObjSchema,
  PulseAnimationSchema, GenericAnimationSchema
]);

export type EasingType = z.infer<typeof EasingTypeSchema>;
export type AnimationTrigger = z.infer<typeof AnimationTriggerSchema>;
export type Animation = z.infer<typeof AnimationSchema>;
export type AnimationAction = Animation['action'];

// Narration Schema
export const NarrationSegmentSchema = z.object({
  id: z.string(),
  text: z.string(),
  start: z.number(),
  duration: z.number(),
  wordTimings: z.array(z.object({ word: z.string(), start: z.number(), end: z.number() })).optional()
});
export const NarrationSchema = z.object({
  segments: z.array(NarrationSegmentSchema)
});
export type NarrationSegment = z.infer<typeof NarrationSegmentSchema>;
export type Narration = z.infer<typeof NarrationSchema>;

// Background Schema
export const BackgroundSchema = z.object({
  type: z.enum(['solid', 'gradient', 'image']),
  color: z.string().optional(),
  gradient: z.object({ from: z.string(), to: z.string(), direction: z.enum(['horizontal', 'vertical', 'diagonal']).optional() }).optional(),
  imageAsset: z.string().optional()
});
export type Background = z.infer<typeof BackgroundSchema>;

// Camera Schema
export const CameraStateSchema = z.object({
  x: z.number(),
  y: z.number(),
  zoom: z.number()
});
export const CameraKeyframeSchema = CameraStateSchema.extend({
  time: z.number(),
  easing: EasingTypeSchema.optional()
});
export type CameraState = z.infer<typeof CameraStateSchema>;
export type CameraKeyframe = z.infer<typeof CameraKeyframeSchema>;

// Transition Schema
export const TransitionSchema = z.object({
  type: z.enum(['fade', 'wipe', 'slide', 'zoom', 'blur', 'shapeReveal', 'matchCut']),
  duration: z.number().optional(),
  direction: z.enum(['left', 'right', 'up', 'down']).optional(),
  persistElements: z.array(z.string()).optional()
});
export type Transition = z.infer<typeof TransitionSchema>;
export type TransitionType = Transition['type'];

// Scene Schema
export const SceneSchema = z.object({
  id: z.string(),
  duration: z.number(),
  background: BackgroundSchema.optional(),
  elements: z.array(ElementSchema),
  animations: z.array(AnimationSchema),
  camera: z.object({
    initial: CameraStateSchema.optional(),
    keyframes: z.array(CameraKeyframeSchema).optional()
  }).optional(),
  transition: TransitionSchema.optional(),
  narration: z.array(NarrationSegmentSchema).optional(),
  template: z.string().optional(),
  debug: z.boolean().optional()
});
export type Scene = z.infer<typeof SceneSchema>;

// Project Schema
export const AnimationProjectSchema = z.object({
  version: z.string(),
  project: z.object({
    id: z.string(),
    title: z.string(),
    duration: z.number().optional(),
    width: z.number(),
    height: z.number(),
    fps: z.number(),
    description: z.string().optional()
  }),
  theme: z.union([ThemeSchema, z.object({ name: z.string() })]),
  assets: z.record(AssetDefinitionSchema),
  narration: NarrationSchema.optional(),
  scenes: z.array(SceneSchema),
  timeline: z.object({
    global: z.record(z.any()).optional()
  }).optional()
});
export type AnimationProject = z.infer<typeof AnimationProjectSchema>;

type ValidationError = {
  code: string;
  message: string;
  scene?: string;
  element?: string;
  animation?: string;
  suggestions?: string[];
};

export function validateAnimationProject(data: unknown): { success: true; data: AnimationProject } | { success: false; errors: ValidationError[] } {
  const parseResult = AnimationProjectSchema.safeParse(data);
  if (!parseResult.success) {
    return { 
      success: false, 
      errors: parseResult.error.errors.map(err => ({
        code: 'SCHEMA_ERROR',
        message: err.message,
        suggestions: [\`Fix \${err.path.join('.')} to be valid\`]
      }))
    };
  }
  return { success: true, data: parseResult.data };
}
`;
fs.writeFileSync(path.join(root, 'src/schemas/index.ts'), schemasContent);


const validatorContent = `import { AnimationProject } from '../schemas';

export type ValidationError = {
  code: string;
  message: string;
  scene?: string;
  element?: string;
  animation?: string;
  suggestions?: string[];
};

export type ValidationWarning = {
  code: string;
  message: string;
  scene?: string;
};

export type ValidationResult = {
  valid: boolean;
  errors: ValidationError[];
  warnings: ValidationWarning[];
};

export function validateProject(project: AnimationProject): ValidationResult {
  const errors: ValidationError[] = [];
  const warnings: ValidationWarning[] = [];

  const assetKeys = Object.keys(project.assets || {});

  project.scenes.forEach(scene => {
    if (scene.duration < 1) {
      errors.push({
        code: 'SCENE_DURATION',
        message: 'Scene duration must be >= 1 second',
        scene: scene.id,
        suggestions: ['Increase the scene duration']
      });
    }

    if (scene.elements.length > 15) {
      errors.push({
        code: 'TOO_MANY_ELEMENTS',
        message: 'Max 15 elements per scene allowed',
        scene: scene.id,
        suggestions: ['Remove some elements to keep it clean']
      });
    }

    if (scene.animations.length > 30) {
      errors.push({
        code: 'TOO_MANY_ANIMATIONS',
        message: 'Max 30 animations per scene allowed',
        scene: scene.id,
        suggestions: ['Simplify the animations']
      });
    }

    const elementIds = new Set(scene.elements.map(e => e.id));

    scene.elements.forEach(el => {
      // Asset references
      if (el.type === 'illustration' || el.type === 'customer') {
        if ('asset' in el && el.asset && !assetKeys.includes(el.asset)) {
          errors.push({
            code: 'MISSING_ASSET',
            message: \`Asset \${el.asset} is not defined in project.assets\`,
            scene: scene.id,
            element: el.id,
            suggestions: ['Define the asset in the project.assets registry']
          });
        }
      }

      // Text limits
      if (el.type === 'text') {
        const tEl = el as any;
        const len = tEl.text.length;
        if (tEl.style === 'title' && len > 60) errors.push({code: 'TEXT_LIMIT', message: 'Title max 60 chars', element: el.id});
        if (tEl.style === 'subtitle' && len > 120) errors.push({code: 'TEXT_LIMIT', message: 'Subtitle max 120 chars', element: el.id});
        if (tEl.style === 'body' && len > 300) errors.push({code: 'TEXT_LIMIT', message: 'Body max 300 chars', element: el.id});
      }

      if (el.type === 'callout' && (el as any).text.length > 200) {
        errors.push({code: 'TEXT_LIMIT', message: 'Callout max 200 chars', element: el.id});
      }

      // Arrow references
      if (el.type === 'arrow') {
        const from = (el as any).from;
        const to = (el as any).to;
        if (from.element && !elementIds.has(from.element)) errors.push({code: 'MISSING_REFERENCE', message: 'Arrow from missing element', element: el.id});
        if (to.element && !elementIds.has(to.element)) errors.push({code: 'MISSING_REFERENCE', message: 'Arrow to missing element', element: el.id});
      }

      if (el.type === 'highlight') {
        if (!elementIds.has((el as any).target)) errors.push({code: 'MISSING_REFERENCE', message: 'Highlight target missing', element: el.id});
      }

      // Anchor references
      if (el.position && typeof el.position === 'object' && 'anchor' in el.position) {
        if (!elementIds.has(el.position.anchor)) errors.push({code: 'MISSING_REFERENCE', message: 'Anchor missing element', element: el.id});
      }
    });

    scene.animations.forEach((anim, i) => {
      const animId = \`anim_\${i}\`;
      if (anim.target !== 'camera' && !elementIds.has(anim.target)) {
        errors.push({
          code: 'MISSING_ANIMATION_TARGET',
          message: \`Animation target \${anim.target} does not exist\`,
          scene: scene.id,
          animation: animId
        });
      }
      
      if (anim.start < 0 || anim.duration < 0) {
         errors.push({
          code: 'NEGATIVE_TIME',
          message: \`Animation start and duration cannot be negative\`,
          scene: scene.id,
          animation: animId
        });
      }

      if (anim.start + anim.duration > scene.duration) {
         errors.push({
          code: 'ANIMATION_OUT_OF_BOUNDS',
          message: \`Animation duration exceeds scene duration\`,
          scene: scene.id,
          animation: animId
        });
      }
    });

  });

  return {
    valid: errors.length === 0,
    errors,
    warnings
  };
}
`;
fs.writeFileSync(path.join(root, 'src/engine/validator/index.ts'), validatorContent);

const themeContent = `import { Theme, AnimationProject } from '../schemas';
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
`;
fs.writeFileSync(path.join(root, 'src/themes/index.ts'), themeContent);

const assetContent = `import React from 'react';
import { AssetRegistry, AssetDefinition } from '../schemas';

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
  // Other placeholders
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
`;
fs.writeFileSync(path.join(root, 'src/assets/registry/index.ts'), assetContent);


const positionResolverContent = `import { Position, AnchorPoint } from '../../schemas';

export type CanvasSize = { width: number; height: number };
export type ResolvedPosition = { x: number; y: number };

export type ElementBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
  anchorPoints: Record<AnchorPoint, ResolvedPosition>;
};

export type BoundsRegistry = Map<string, ElementBounds>;

export function resolvePosition(
  position: Position | undefined,
  elementSize: { width: number; height: number },
  canvas: CanvasSize,
  boundsRegistry: BoundsRegistry
): ResolvedPosition {
  if (!position) return { x: 0, y: 0 };

  if (typeof position === 'string') {
    // Semantic position
    const map: Record<string, ResolvedPosition> = {
      'top': { x: 960, y: 120 },
      'top_left': { x: 200, y: 120 },
      'top_center': { x: 960, y: 120 },
      'top_right': { x: 1720, y: 120 },
      'center_left': { x: 200, y: 540 },
      'center': { x: 960, y: 540 },
      'center_right': { x: 1720, y: 540 },
      'bottom_left': { x: 200, y: 900 },
      'bottom_center': { x: 960, y: 900 },
      'bottom_right': { x: 1720, y: 900 },
    };
    return map[position] || { x: canvas.width / 2, y: canvas.height / 2 };
  }
  
  if ('anchor' in position) {
    const bounds = boundsRegistry.get(position.anchor);
    if (!bounds) return { x: 0, y: 0 };
    const pt = getAnchorPoint(bounds, position.location);
    return {
      x: pt.x + (position.offset?.x || 0),
      y: pt.y + (position.offset?.y || 0)
    };
  }
  
  return position as ResolvedPosition;
}

export function getAnchorPoint(bounds: ElementBounds, anchor: AnchorPoint): ResolvedPosition {
  return bounds.anchorPoints[anchor];
}
`;
fs.writeFileSync(path.join(root, 'src/engine/compiler/positionResolver.ts'), positionResolverContent);

const defaultSizesContent = `export const defaultSizes: Record<string, { width: number; height: number }> = {
  text: { width: 200, height: 50 },
  shape: { width: 100, height: 100 },
  icon: { width: 50, height: 50 },
  illustration: { width: 200, height: 200 },
  chart: { width: 400, height: 300 }
};
`;
fs.writeFileSync(path.join(root, 'src/engine/compiler/defaultSizes.ts'), defaultSizesContent);

console.log("Bootstrap complete.");
