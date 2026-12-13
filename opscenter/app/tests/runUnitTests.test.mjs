// Date: 2026-12-13
// Purpose: `npm test` discovers tests/*.test.mjs instead of listing them (tools/run-unit-tests.mjs), so two
// pull requests that each add a test never conflict on package.json. A browser test is told apart by what it
// imports and is left to `npm run test:browser`.
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { isBrowserTest, unitTests } from '../tools/run-unit-tests.mjs'

test('a file that imports the shared browser is a browser test', () => {
  assert.equal(isBrowserTest("import { sharedBrowser } from './sharedBrowser.mjs'\n"), true)
})

test('a file that imports the browser gate or the Chrome arguments is a browser test', () => {
  assert.equal(isBrowserTest("import { browserGate } from './browserGate.mjs'\n"), true)
  assert.equal(isBrowserTest("import { browserGate, chromeArgs } from './browserGate.mjs'\n"), true)
})

test('the bundle that imports other test files is a browser test', () => {
  assert.equal(isBrowserTest("import './axe.test.mjs'\n"), true)
})

test('stopChrome alone is a unit test, and so is a plain one', () => {
  assert.equal(isBrowserTest("import { stopChrome } from './browserGate.mjs'\n"), false)
  assert.equal(isBrowserTest("import assert from 'node:assert/strict'\n"), false)
})

test('discovery lists unit tests only, sorted, and ignores other files', () => {
  const dir = mkdtempSync(join(tmpdir(), 'unit-tests-'))
  try {
    writeFileSync(join(dir, 'b.test.mjs'), "import { test } from 'node:test'\n")
    writeFileSync(join(dir, 'a.test.mjs'), "import { test } from 'node:test'\n")
    writeFileSync(join(dir, 'c.test.mjs'), "import { sharedBrowser } from './sharedBrowser.mjs'\n")
    writeFileSync(join(dir, 'helper.mjs'), 'export const x = 1\n')
    assert.deepEqual(unitTests(dir), ['a.test.mjs', 'b.test.mjs'])
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})
