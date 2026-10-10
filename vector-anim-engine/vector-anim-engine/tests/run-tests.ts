#!/usr/bin/env ts-node
import { readdirSync } from 'fs'
import { join } from 'path'
import { execSync } from 'child_process'

const testsDir = __dirname
const testFiles = readdirSync(testsDir)
  .filter((f) => f.endsWith('.test.ts'))
  .map((f) => join(testsDir, f))

console.log('🧪 Starting Vector Animation & Scene Engine Test Runner...\n')

let anyFailed = false

for (const testFile of testFiles) {
  const fileName = testFile.split(/[/\\]/).pop()
  console.log(`▶ Running ${fileName}...`)
  try {
    execSync(`npx ts-node "${testFile}"`, {
      stdio: 'inherit',
      cwd: join(__dirname, '..'),
    })
    console.log(`✔ ${fileName} passed\n`)
  } catch (err: any) {
    console.error(`✖ ${fileName} failed\n`)
    anyFailed = true
  }
}

if (anyFailed) {
  console.error('💥 Test suite failed.')
  process.exit(1)
} else {
  console.log('🎉 All test suites passed successfully!')
}
