#!/usr/bin/env ts-node
import { readFileSync, readdirSync } from 'fs'
import { join } from 'path'
import { validateAnimationProject } from '../src/schemas'
import { validateProject } from '../src/engine/validator'

const examplesDir = join(__dirname, '../examples')
const jsonFiles = readdirSync(examplesDir).filter((f) => f.endsWith('.json'))

console.log('🔍 Validating all Educational Animation Project JSON files...\n')
let allPassed = true

for (const file of jsonFiles) {
  const filePath = join(examplesDir, file)
  let data: any
  try {
    data = JSON.parse(readFileSync(filePath, 'utf-8'))
  } catch (err: any) {
    console.error(`❌ ${file}: Invalid JSON syntax: ${err.message}`)
    allPassed = false
    continue
  }

  // Schema Validation (Zod)
  const schemaResult = validateAnimationProject(data)
  if (!schemaResult.success) {
    console.error(`❌ ${file}: Schema validation failed:`)
    schemaResult.errors.forEach((e) => console.error(`   - ${e.message} ${e.suggestions?.join(' ') || ''}`))
    allPassed = false
    continue
  }

  // Semantic Business Validator
  const bizResult = validateProject(schemaResult.data)
  if (!bizResult.valid) {
    console.error(`❌ ${file}: Business rule validation failed:`)
    bizResult.errors.forEach((e) => console.error(`   - [${e.code}] ${e.message} (Scene: ${e.scene || 'N/A'})`))
    allPassed = false
    continue
  }

  const sceneCount = schemaResult.data.scenes.length
  const totalDuration = schemaResult.data.scenes.reduce((acc, s) => acc + s.duration, 0)
  console.log(`✅ ${file.padEnd(28)} | ${sceneCount} scene(s) | ${totalDuration}s total duration`)
}

console.log(`\n${allPassed ? '🎉 All 5 example projects passed schema and semantic validation!' : '💥 Some validation checks failed.'}\n`)

if (!allPassed) {
  process.exit(1)
}
