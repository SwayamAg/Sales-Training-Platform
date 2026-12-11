#!/usr/bin/env ts-node
import { readFileSync, existsSync, mkdirSync, writeFileSync } from 'fs'
import { tmpdir } from 'os'
import { resolve, basename, join, dirname } from 'path'
import { execSync } from 'child_process'
import { validateAnimationProject } from '../src/schemas'
import { validateProject } from '../src/engine/validator'

async function main() {
  const args = process.argv.slice(2)
  const jsonFile = args.find((a) => !a.startsWith('--'))
  const isDebug = args.includes('--debug')
  const isPreview = args.includes('--preview')

  if (!jsonFile) {
    console.log(`
🎬 Vector Animation & Scene Engine CLI

Usage:
  npx ts-node scripts/render.ts <json-file> [--debug] [--preview]

Examples:
  npx ts-node scripts/render.ts examples/why-life-insurance.json
  npx ts-node scripts/render.ts examples/protection-gap.json --preview
  npx ts-node scripts/render.ts examples/policy-comparison.json --debug
`)
    process.exit(1)
  }

  const filePath = resolve(process.cwd(), jsonFile)
  if (!existsSync(filePath)) {
    console.error(`❌ Error: File not found: ${filePath}`)
    process.exit(1)
  }

  let projectData: any
  try {
    projectData = JSON.parse(readFileSync(filePath, 'utf-8'))
  } catch (err: any) {
    console.error(`❌ Error: Invalid JSON in ${jsonFile}: ${err.message}`)
    process.exit(1)
  }

  console.log(`🔍 Validating ${basename(filePath)}...`)
  const schemaResult = validateAnimationProject(projectData)
  if (!schemaResult.success) {
    console.error('❌ Schema Validation Failed:')
    schemaResult.errors.forEach((e) => console.error(`  - ${e.message}`))
    process.exit(1)
  }

  const bizResult = validateProject(schemaResult.data)
  if (!bizResult.valid) {
    console.error('❌ Business Rules Validation Failed:')
    bizResult.errors.forEach((e) => console.error(`  - [${e.code}] ${e.message}`))
    process.exit(1)
  }

  console.log(`✅ Project '${schemaResult.data.project.title}' is valid!`)

  // --out <file.mp4> writes the video there; the default is output/<name>.mp4
  const outArg = args.find((a) => a.startsWith('--out='))
  const baseName = basename(filePath, '.json')
  const outMp4 = outArg ? resolve(process.cwd(), outArg.slice('--out='.length)) : join(resolve(process.cwd(), 'output'), `${baseName}.mp4`)
  if (!existsSync(dirname(outMp4))) {
    mkdirSync(dirname(outMp4), { recursive: true })
  }
  const compositionId = isDebug ? 'AnimationProjectDebug' : 'AnimationProject'

  // Props go through a file: a JSON string on the command line breaks on Windows (no single-quote
  // quoting in cmd.exe, and an ~8 KB command-line limit that a real project exceeds)
  const propsFile = join(tmpdir(), `vector-anim-props-${process.pid}-${Date.now()}.json`)
  writeFileSync(propsFile, JSON.stringify({ project: schemaResult.data, debug: isDebug }), 'utf-8')

  if (isPreview) {
    console.log(`\n🚀 Launching Remotion Preview Studio...`)
    execSync(`npx remotion preview src/video/index.ts --props="${propsFile}"`, {
      stdio: 'inherit',
      cwd: resolve(__dirname, '..'),
    })
  } else {
    console.log(`\n🎥 Rendering final video to: ${outMp4}`)
    console.log(`   Dimensions: ${schemaResult.data.project.width}x${schemaResult.data.project.height}`)
    console.log(`   FPS: ${schemaResult.data.project.fps}`)
    console.log(`   Composition: ${compositionId}\n`)

    try {
      execSync(
        `npx remotion render src/video/index.ts ${compositionId} "${outMp4}" --props="${propsFile}" --jpeg-quality=95 --crf=16`,
        {
          stdio: 'inherit',
          cwd: resolve(__dirname, '..'),
        }
      )
      console.log(`\n🎉 Render complete! Output saved to: ${outMp4}`)
    } catch (err: any) {
      console.error(`\n❌ Render failed: ${err.message}`)
      process.exit(1)
    }
  }
}

main().catch(console.error)
