// The tracker, change desk and documentation home are named by the consumer (DESIGN.md 12.72), so no page may name one itself.
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { parseAst } from 'vite'
import { boardUrl, itemUrl, toolName } from '../src/lib/toolNames.ts'

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src')
const TOOL = /\b(Jira|Confluence|Atlassian|JSM)\b/
// The one file that may spell the default names.
const HOME = 'lib/toolNames.ts'

/** Every string, template part and JSX text in the source that names a tool. Comments and import paths are not text a person sees. */
function toolText(code, lang = 'tsx') {
  const hits = []
  const walk = (node) => {
    if (Array.isArray(node)) return node.forEach(walk)
    if (!node || typeof node !== 'object') return
    if (['ImportDeclaration', 'ImportExpression', 'ExportAllDeclaration'].includes(node.type)) return
    const text = node.type === 'TemplateElement' ? node.value.cooked : ['Literal', 'JSXText'].includes(node.type) ? node.value : null
    if (typeof text === 'string' && TOOL.test(text)) hits.push(text.trim())
    for (const [k, v] of Object.entries(node)) if (k !== 'loc' && k !== 'range') walk(v)
  }
  walk(parseAst(code, { lang }))
  return hits
}

test('no page or component names a tool in its own text', () => {
  const files = readdirSync(SRC, { recursive: true }).map(String).filter((f) => /\.tsx?$/.test(f) && !f.endsWith('.d.ts'))
  assert.ok(files.length > 100, 'the scan reads the whole app')
  const hits = files
    .filter((f) => f !== HOME)
    .flatMap((f) => toolText(readFileSync(join(SRC, f), 'utf8'), f.endsWith('x') ? 'tsx' : 'ts').map((t) => `${relative('.', f)}: ${t}`))
  assert.deepEqual(hits, [], 'use TRACKER_NAME, CHANGES_NAME or DOCS_NAME from lib/config.ts')
})

test('the guard sees every kind of visible text and skips comments, imports and identifiers', () => {
  assert.equal(toolText('const a = <p>Open in Jira</p>').length, 1)
  assert.equal(toolText('const a = <p aria-label="Jira board" data-tip={`from Confluence ${1}`} />').length, 2)
  assert.equal(toolText("const a = { label: 'JSM' }").length, 1)
  assert.deepEqual(toolText("import x from './Jira'\n// Jira\nconst b = <TackleJira />"), [])
})

test('a name is trimmed to one line, and an unset or blank one is the default', () => {
  assert.equal(toolName('  Work \n items ', 'Jira'), 'Work items')
  for (const raw of [undefined, null, '', '  ', 3]) assert.equal(toolName(raw, 'Jira'), 'Jira')
})

test('config.ts reads the three names at build time', () => {
  const config = readFileSync(join(SRC, 'lib/config.ts'), 'utf8')
  for (const v of ['VITE_TRACKER_NAME', 'VITE_CHANGES_NAME', 'VITE_DOCS_NAME']) assert.ok(config.includes(`import.meta.env.${v}`), v)
})

test('only a real board address makes a board link', () => {
  assert.equal(boardUrl('https://tracker.example/board/3'), 'https://tracker.example/board/3')
  for (const raw of [undefined, null, '', 0, '/board/3', 'https://tracker_host/board', 'https://placeholder/board', 'javascript:alert(1)']) assert.equal(boardUrl(raw), null, String(raw))
})

test('a ticket or page link needs a real base address, and joins it with one slash', () => {
  assert.equal(itemUrl('https://tracker.example/browse/', 'AB-1'), 'https://tracker.example/browse/AB-1')
  assert.equal(itemUrl(' https://tracker.example/browse ', 7), 'https://tracker.example/browse/7')
  assert.equal(itemUrl('https://tracker.example/browse', '../x'), 'https://tracker.example/browse/..%2Fx')
  for (const base of [undefined, '', 'https://tracker_host/browse', 'javascript:alert(1)']) assert.equal(itemUrl(base, 'AB-1'), null, String(base))
  for (const id of [undefined, null, '']) assert.equal(itemUrl('https://tracker.example/browse', id), null, String(id))
})

test('no source file links to a placeholder host', () => {
  const files = readdirSync(SRC, { recursive: true }).map(String).filter((f) => /\.tsx?$/.test(f))
  const hits = files.filter((f) => /https?:\/\/[a-z0-9]*_[a-z0-9_]*\//i.test(readFileSync(join(SRC, f), 'utf8')))
  assert.deepEqual(hits, [], 'use ticketUrl or docPageUrl from lib/config.ts')
})
