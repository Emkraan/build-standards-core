#!/usr/bin/env node
/*
 * Runs every unit test in tests/ with `node --test`: discovery, not a list. A pull request that adds
 * tests/foo.test.mjs is run without editing package.json, so two pull requests never conflict on a
 * hand-kept list (the fleet rule "Shared append-only files", docs/standards/monorepo-standard.md).
 *
 * A file that needs a real browser is not a unit test and is run by `npm run test:browser` instead.
 * It is told apart by what it imports: the shared browser, or the browser gate and its Chrome
 * arguments. A file that only imports stopChrome from the gate (a unit test on stand-in
 * processes) stays a unit test.
 *
 * Usage: node tools/run-unit-tests.mjs [--list]
 */
import { spawnSync } from 'node:child_process'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const BROWSER_IMPORT =
  /from\s*['"]\.\/sharedBrowser\.mjs['"]|\b(browserGate|chromeArgs)\b[^;\n]*from\s*['"]\.\/browserGate\.mjs['"]|^import\s+['"]\.\/\w+\.test\.mjs['"]/m

export function isBrowserTest(source) {
  return BROWSER_IMPORT.test(source)
}

export function unitTests(dir) {
  return readdirSync(dir)
    .filter((name) => name.endsWith('.test.mjs'))
    .filter((name) => !isBrowserTest(readFileSync(resolve(dir, name), 'utf8')))
    .sort()
}

const here = dirname(fileURLToPath(import.meta.url))
const tests = resolve(here, '..', 'tests')
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const files = unitTests(tests)
  if (process.argv.includes('--list')) {
    console.log(files.join('\n'))
  } else if (!files.length) {
    console.error('run-unit-tests: no unit tests found in tests/')
    process.exit(1)
  } else {
    const run = spawnSync(process.execPath, ['--test', ...files.map((f) => `tests/${f}`)], {
      cwd: resolve(here, '..'),
      stdio: 'inherit',
    })
    process.exit(run.status ?? 1)
  }
}
