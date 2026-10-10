import { z } from 'zod';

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
        suggestions: [`Fix ${err.path.join('.')} to be valid`]
      }))
    };
  }
  return { success: true, data: parseResult.data };
}
