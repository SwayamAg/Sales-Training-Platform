import { AnimationProject } from '../../schemas';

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
            message: `Asset ${el.asset} is not defined in project.assets`,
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
      const animId = `anim_${i}`;
      if (anim.target !== 'camera' && !elementIds.has(anim.target)) {
        errors.push({
          code: 'MISSING_ANIMATION_TARGET',
          message: `Animation target ${anim.target} does not exist`,
          scene: scene.id,
          animation: animId
        });
      }
      
      if (anim.start < 0 || anim.duration < 0) {
         errors.push({
          code: 'NEGATIVE_TIME',
          message: `Animation start and duration cannot be negative`,
          scene: scene.id,
          animation: animId
        });
      }

      if (anim.start + anim.duration > scene.duration) {
         errors.push({
          code: 'ANIMATION_OUT_OF_BOUNDS',
          message: `Animation duration exceeds scene duration`,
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
