// Small text must be readable on its own background and every control must have a name. The browser axe run covers
// the empty shell only, so the rules that broke with real rows on the page are pinned here.
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const SRC = new URL('../src/', import.meta.url).pathname
const files = (ext) => readdirSync(SRC, { recursive: true }).filter((f) => f.endsWith(ext)).map((f) => [f, readFileSync(join(SRC, f), 'utf8')])
const css = files('.css')
const tsx = files('.tsx')
const sheet = (name) => css.find(([f]) => f === name)[1]

test('text never uses the accent fill step', () => {
  for (const [f, s] of css) assert.doesNotMatch(s, /^\s*color: var\(--accent\);/m, `${f}: use --accent-bright for text`)
})

test('priority chips and link initials mix their hue toward the text colour', () => {
  const table = sheet('components/ActionTable.css')
  assert.doesNotMatch(table, /^\s*color: var\(--at-ink\);/m)
  assert.equal(table.match(/^\s*color: color-mix\(in oklab, var\(--at-ink\) 70%, var\(--text-primary\)\);/gm).length, 2)
  assert.match(sheet('pages/Links.css'), /\.lk-tile \.hue-tile \{[^}]*color: color-mix\([^}]*var\(--text-primary\)\)/)
})

test('a link inside a sentence is underlined', () => {
  assert.match(sheet('index.css'), /:where\([^)]*\.rh-line\) a:not\(\[class\]\) \{\s*text-decoration: underline/)
})

test('every table column has a header text', () => {
  for (const [f, s] of tsx) assert.doesNotMatch(s, /^\s*header: (''|""),/m, `${f}: name the column and set hideHeader`)
})

test('a person card is not a button around other buttons', async () => {
  // Rendered, not read: a kit card can add the button role by itself.
  const vite = await createServer({ root: join(SRC, '..'), server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  try {
    const { PersonCard } = await vite.ssrLoadModule('/src/pages/people/PersonCard.tsx')
    const html = renderToStaticMarkup(createElement(PersonCard, { name: 'Sample Person', selected: true, onPick: () => {} }))
    const card = html.slice(0, html.indexOf('>') + 1)
    assert.match(card, /pp-person/)
    assert.doesNotMatch(card, /role=|tabindex=/i, `the card itself is not a control: ${card}`)
    assert.match(html, /<button type="button" class="pp-person-name" aria-pressed="true">Sample Person<\/button>/)
  } finally {
    await vite.close()
  }
})
