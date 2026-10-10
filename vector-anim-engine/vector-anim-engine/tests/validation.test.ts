import { test } from 'node:test'
import assert from 'node:assert'
import { validateAnimationProject } from '../src/schemas'
import { validateProject } from '../src/engine/validator'

test('Validation Test Suite', async (t) => {
  await t.test('Valid minimal project passes schema validation', () => {
    const project = {
      version: '1.0',
      project: { id: 'test_p', title: 'Test Project', width: 1920, height: 1080, fps: 30 },
      theme: { name: 'insurance_training' },
      assets: {
        family_01: { type: 'illustration', category: 'customer', version: '1.0' },
      },
      scenes: [
        {
          id: 's1',
          duration: 5,
          elements: [
            { id: 't1', type: 'text', text: 'Hello', style: 'title' },
          ],
          animations: [
            { target: 't1', action: 'fadeIn', start: 0, duration: 1 },
          ],
        },
      ],
    }

    const res = validateAnimationProject(project)
    assert.strictEqual(res.success, true)
    if (res.success) {
      const bizRes = validateProject(res.data)
      assert.strictEqual(bizRes.valid, true)
      assert.strictEqual(bizRes.errors.length, 0)
    }
  })

  await t.test('Missing asset reference triggers semantic error', () => {
    const project = {
      version: '1.0',
      project: { id: 'test_p', title: 'Test', width: 1920, height: 1080, fps: 30 },
      theme: { name: 'insurance_training' },
      assets: {}, // Empty assets!
      scenes: [
        {
          id: 's1',
          duration: 5,
          elements: [
            { id: 'fam', type: 'illustration', asset: 'non_existent_family' },
          ],
          animations: [],
        },
      ],
    }

    const res = validateAnimationProject(project)
    assert.strictEqual(res.success, true)
    if (res.success) {
      const bizRes = validateProject(res.data)
      assert.strictEqual(bizRes.valid, false)
      const assetErr = bizRes.errors.find((e) => e.code === 'MISSING_ASSET')
      assert.ok(assetErr, 'Expected MISSING_ASSET error')
    }
  })

  await t.test('Animation targeting non-existent element triggers error', () => {
    const project = {
      version: '1.0',
      project: { id: 'test_p', title: 'Test', width: 1920, height: 1080, fps: 30 },
      theme: { name: 'insurance_training' },
      assets: {},
      scenes: [
        {
          id: 's1',
          duration: 5,
          elements: [{ id: 'elem_a', type: 'text', text: 'A' }],
          animations: [
            { target: 'elem_phantom', action: 'fadeIn', start: 0, duration: 1 },
          ],
        },
      ],
    }

    const res = validateAnimationProject(project)
    assert.strictEqual(res.success, true)
    if (res.success) {
      const bizRes = validateProject(res.data)
      assert.strictEqual(bizRes.valid, false)
      const targetErr = bizRes.errors.find((e) => e.code === 'MISSING_ANIMATION_TARGET')
      assert.ok(targetErr, 'Expected MISSING_ANIMATION_TARGET error')
    }
  })

  await t.test('Animation exceeding scene duration triggers error', () => {
    const project = {
      version: '1.0',
      project: { id: 'test_p', title: 'Test', width: 1920, height: 1080, fps: 30 },
      theme: { name: 'insurance_training' },
      assets: {},
      scenes: [
        {
          id: 's1',
          duration: 4,
          elements: [{ id: 't1', type: 'text', text: 'Hello' }],
          animations: [
            { target: 't1', action: 'fadeIn', start: 2, duration: 3 }, // 2 + 3 = 5 > 4
          ],
        },
      ],
    }

    const res = validateAnimationProject(project)
    assert.strictEqual(res.success, true)
    if (res.success) {
      const bizRes = validateProject(res.data)
      assert.strictEqual(bizRes.valid, false)
      const boundErr = bizRes.errors.find((e) => e.code === 'ANIMATION_OUT_OF_BOUNDS')
      assert.ok(boundErr, 'Expected ANIMATION_OUT_OF_BOUNDS error')
    }
  })
})
