import { test } from 'node:test'
import assert from 'node:assert'
import {
  buildGlobalTimeline,
  globalFrameToLocalFrame,
  getScenesAtFrame,
  getTransitionFrames,
} from '../src/engine/timeline'
import type { Scene } from '../src/schemas'

test('Timeline Suite', async (t) => {
  await t.test('Single scene builds correct frame boundaries', () => {
    const scenes: Scene[] = [
      { id: 's1', duration: 10, elements: [], animations: [] },
    ]
    const timeline = buildGlobalTimeline(scenes, 30)

    assert.strictEqual(timeline.totalFrames, 300)
    assert.strictEqual(timeline.scenes.length, 1)
    assert.strictEqual(timeline.scenes[0].startFrame, 0)
    assert.strictEqual(timeline.scenes[0].endFrame, 300)
    assert.strictEqual(timeline.scenes[0].durationFrames, 300)
  })

  await t.test('Multi-scene with sequential playback', () => {
    const scenes: Scene[] = [
      { id: 's1', duration: 4, elements: [], animations: [] },
      { id: 's2', duration: 6, elements: [], animations: [] },
    ]
    const timeline = buildGlobalTimeline(scenes, 30)

    assert.strictEqual(timeline.scenes[0].startFrame, 0)
    assert.strictEqual(timeline.scenes[0].endFrame, 120)
    assert.strictEqual(timeline.scenes[1].startFrame, 120)
    assert.strictEqual(timeline.scenes[1].endFrame, 300)
    assert.strictEqual(timeline.totalFrames, 300)
  })

  await t.test('Multi-scene with transition overlap', () => {
    const scenes: Scene[] = [
      {
        id: 's1',
        duration: 4,
        elements: [],
        animations: [],
        transition: { type: 'fade', duration: 1 }, // 1s = 30 frames overlap
      },
      { id: 's2', duration: 5, elements: [], animations: [] },
    ]
    const timeline = buildGlobalTimeline(scenes, 30)

    assert.strictEqual(timeline.scenes[0].startFrame, 0)
    assert.strictEqual(timeline.scenes[0].durationFrames, 120)
    // Cursor advances by 120 - 30 = 90
    assert.strictEqual(timeline.scenes[1].startFrame, 90)
    assert.strictEqual(timeline.scenes[1].endFrame, 90 + 150)
  })

  await t.test('Frame to local frame conversion', () => {
    const entry = {
      sceneId: 's2',
      startFrame: 150,
      endFrame: 300,
      durationFrames: 150,
      transitionInFrames: 0,
      transitionOutFrames: 0,
    }
    assert.strictEqual(globalFrameToLocalFrame(entry, 175), 25)
    assert.strictEqual(globalFrameToLocalFrame(entry, 150), 0)
  })

  await t.test('Find active scene at specific global frame', () => {
    const scenes: Scene[] = [
      { id: 's1', duration: 2, elements: [], animations: [] }, // 0..60
      { id: 's2', duration: 3, elements: [], animations: [] }, // 60..150
    ]
    const timeline = buildGlobalTimeline(scenes, 30)

    const activeAt30 = getScenesAtFrame(timeline, 30)
    assert.strictEqual(activeAt30.length, 1)
    assert.strictEqual(activeAt30[0].entry.sceneId, 's1')
    assert.strictEqual(activeAt30[0].localFrame, 30)

    const activeAt100 = getScenesAtFrame(timeline, 100)
    assert.strictEqual(activeAt100.length, 1)
    assert.strictEqual(activeAt100[0].entry.sceneId, 's2')
    assert.strictEqual(activeAt100[0].localFrame, 40)
  })
})
