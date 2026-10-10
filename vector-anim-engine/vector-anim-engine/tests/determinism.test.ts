import { test } from 'node:test'
import assert from 'node:assert'
import {
  computeOpacity,
  computeTransform,
  computeCounterValue,
  computeTypeTextProgress,
} from '../src/animations'
import { easings } from '../src/animations/easing'
import { resolvePosition } from '../src/engine/compiler/positionResolver'
import type { Animation } from '../src/schemas'

test('Determinism Test Suite', async (t) => {
  await t.test('Animation interpolation is 100% deterministic at exact frames', () => {
    const anims: Animation[] = [
      { target: 'box', action: 'fadeIn', start: 1, duration: 2, easing: 'easeOut' },
      { target: 'box', action: 'scale', start: 1, duration: 2, from: 0.5, to: 1.5, easing: 'easeInOut' },
    ]

    // Sample at frame 45 (1.5 seconds in at 30fps)
    const run1_opacity = computeOpacity(anims, 'box', 45, 30)
    const run2_opacity = computeOpacity(anims, 'box', 45, 30)
    assert.strictEqual(run1_opacity, run2_opacity)

    const run1_transform = computeTransform(anims, 'box', 45, 30)
    const run2_transform = computeTransform(anims, 'box', 45, 30)
    assert.strictEqual(run1_transform, run2_transform)
  })

  await t.test('Numeric counter values are deterministic and non-random', () => {
    const counterAnim: Animation[] = [
      { target: 'metric_a', action: 'counter', start: 0, duration: 3, from: 0, to: 1000000 },
    ]

    const valA = computeCounterValue(counterAnim, 'metric_a', 1000000, 45, 30) // halfway
    const valB = computeCounterValue(counterAnim, 'metric_a', 1000000, 45, 30)
    assert.strictEqual(valA, valB)
    assert.strictEqual(valA, 500000)
  })

  await t.test('Semantic position resolution is identical across runs', () => {
    const canvas = { width: 1920, height: 1080 }
    const boundsRegistry = new Map()

    const pos1 = resolvePosition('center', { width: 300, height: 200 }, canvas, boundsRegistry)
    const pos2 = resolvePosition('center', { width: 300, height: 200 }, canvas, boundsRegistry)
    assert.deepStrictEqual(pos1, pos2)
    assert.strictEqual(pos1.x, 960)
    assert.strictEqual(pos1.y, 540)
  })

  await t.test('Easing functions are mathematically pure', () => {
    for (const [name, fn] of Object.entries(easings)) {
      const e0 = fn(0)
      const e1 = fn(1)
      assert.ok(Math.abs(e0) < 0.001, `Easing ${name}(0) should be ~0, got ${e0}`)
      assert.ok(Math.abs(e1 - 1) < 0.001, `Easing ${name}(1) should be ~1, got ${e1}`)
    }
  })
})
