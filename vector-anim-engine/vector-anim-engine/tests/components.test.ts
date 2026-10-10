import { test } from 'node:test'
import assert from 'node:assert'
import { formatNumber } from '../src/components/Number'
import { getAssetComponent, validateAssetExists, BUILT_IN_ASSETS } from '../src/assets/registry'
import { computeCameraTransform, identityCamera } from '../src/engine/camera'
import { ConceptIntroTemplate, ProtectionGapTemplate, compileTemplate } from '../src/templates'
import type { Scene } from '../src/schemas'

test('Components & Engine Utilities Suite', async (t) => {
  await t.test('Financial number formatter formats Indian currency and metrics', () => {
    assert.strictEqual(formatNumber(1000000, 'lakh'), '10L')
    assert.strictEqual(formatNumber(1250000, 'lakh'), '12.5L')
    assert.strictEqual(formatNumber(10000000, 'crore'), '1Cr')
    assert.strictEqual(formatNumber(25000000, 'crore'), '2.5Cr')
    assert.strictEqual(formatNumber(18, 'percent'), '18%')
  })

  await t.test('Built-in Asset Registry resolves key insurance assets', () => {
    assert.ok(validateAssetExists('family_01', BUILT_IN_ASSETS))
    assert.ok(validateAssetExists('shield_01', BUILT_IN_ASSETS))
    assert.ok(validateAssetExists('money_01', BUILT_IN_ASSETS))
    assert.ok(validateAssetExists('risk_01', BUILT_IN_ASSETS))
    assert.ok(validateAssetExists('advisor_01', BUILT_IN_ASSETS))

    const shieldComp = getAssetComponent('shield_01')
    assert.ok(shieldComp !== null)
  })

  await t.test('Camera system calculates zoom and pan with easing', () => {
    const scene: Scene = {
      id: 'cam_test',
      duration: 10,
      elements: [{ id: 'target_box', type: 'text', text: 'Target' }],
      animations: [
        { target: 'camera', action: 'cameraZoom', start: 2, duration: 4, zoom: 1.5, easing: 'smooth' },
      ],
    }

    // At frame 0 (before animation)
    const camAt0 = computeCameraTransform(scene, 0, 30)
    assert.strictEqual(camAt0.scale, 1)

    // At frame 180 (6s in, after animation ends)
    const camAtEnd = computeCameraTransform(scene, 180, 30)
    assert.ok(Math.abs(camAtEnd.scale - 1.5) < 0.01)
  })

  await t.test('Templates compile semantic definitions into standard scene objects', () => {
    const introScene = ConceptIntroTemplate({
      title: 'Term Insurance Basics',
      subtitle: 'Pure Risk Protection',
      icon: 'shield_01',
    })

    assert.strictEqual(introScene.elements.length, 3)
    assert.ok(introScene.animations.length >= 2)

    const gapScene = ProtectionGapTemplate({
      income: 1000000,
      years: 10,
      assets: 2000000,
      loans: 3000000,
    })

    assert.strictEqual(gapScene.elements[0].type, 'calculation')
    const calcEl = gapScene.elements[0] as any
    const resLine = calcEl.lines.find((l: any) => l.isResult)
    assert.strictEqual(resLine.value, 11000000) // (10L * 10) - 20L + 30L = 1.1Cr
  })
})
