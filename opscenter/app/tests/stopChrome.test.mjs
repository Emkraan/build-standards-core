// stopChrome (tests/browserGate.mjs) on stand-in processes, never a real browser: it must try the DevTools
// Browser.close first, then SIGTERM, then SIGKILL, and signal only the pid or group it was given.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { createServer } from 'node:http'
import { test } from 'node:test'
import { stopChrome } from './browserGate.mjs'

// A stand-in browser. It prints ready once its handlers are in place, quits on SIGINT, and either
// quits or ignores SIGTERM. Only SIGKILL stops one that ignores it.
const standIn = async ({ ignoreTerm = false, detached = false } = {}) => {
  const script = `process.on('SIGINT', () => process.exit(0))
process.on('SIGTERM', () => { ${ignoreTerm ? '' : 'process.exit(0)'} })
setInterval(() => {}, 1000)
console.log('ready')`
  const child = spawn(process.execPath, ['-e', script], { stdio: ['ignore', 'pipe', 'inherit'], detached })
  await new Promise((resolve) => child.stdout.once('data', resolve))
  return child
}

const gone = (pid) => {
  try {
    process.kill(pid, 0)
    return false
  } catch (e) {
    return e.code === 'ESRCH'
  }
}

// A DevTools stand-in: /json/version names a websocket, and a Browser.close frame on it makes the
// stand-in quit the way Chrome does, with SIGINT here so the test can tell it from SIGTERM.
const devtools = (child) =>
  new Promise((resolve) => {
    const seen = []
    const srv = createServer((_req, res) => {
      const { port } = srv.address()
      res.end(JSON.stringify({ webSocketDebuggerUrl: `ws://127.0.0.1:${port}/devtools/browser/x` }))
    })
    srv.on('upgrade', (req, socket) => {
      const accept = createHash('sha1').update(`${req.headers['sec-websocket-key']}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`).digest('base64')
      socket.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`)
      socket.on('data', (buf) => {
        if ((buf[0] & 0x0f) === 8) {
          socket.end(Buffer.from([0x88, 0x00]))
          return
        }
        const len = buf[1] & 0x7f
        const mask = buf.subarray(2, 6)
        const payload = Buffer.from(buf.subarray(6, 6 + len).map((b, i) => b ^ mask[i % 4]))
        const msg = JSON.parse(payload.toString())
        seen.push(msg.method)
        const reply = Buffer.from(JSON.stringify({ id: msg.id, result: {} }))
        socket.write(Buffer.concat([Buffer.from([0x81, reply.length]), reply]))
        if (msg.method === 'Browser.close') process.kill(child.pid, 'SIGINT')
      })
      socket.on('error', () => {})
    })
    srv.listen(0, '127.0.0.1', () => resolve({ srv, seen, port: srv.address().port }))
  })

test('Browser.close over DevTools comes first and no signal is needed', async () => {
  const child = await standIn({ ignoreTerm: true })
  const { srv, seen, port } = await devtools(child)
  try {
    assert.equal(await stopChrome(child, { port }), 'closed')
    assert.deepEqual(seen, ['Browser.close'])
    assert.ok(gone(child.pid))
  } finally {
    srv.close()
    srv.closeAllConnections()
    child.kill('SIGKILL')
  }
})

test('with no DevTools answer it falls back to SIGTERM', async () => {
  const child = await standIn()
  assert.equal(await stopChrome(child, { port: 1, closeMs: 100 }), 'sigterm')
  assert.ok(gone(child.pid))
})

test('a process that ignores SIGTERM is SIGKILLed as the last resort', async () => {
  const child = await standIn({ ignoreTerm: true })
  assert.equal(await stopChrome(child, { closeMs: 100, termMs: 200 }), 'sigkill')
  assert.ok(gone(child.pid))
})

test('a detached browser is stopped through its own process group', async () => {
  const child = await standIn({ detached: true })
  assert.equal(await stopChrome(child, { closeMs: 100, group: true }), 'sigterm')
  assert.ok(gone(child.pid))
})

test('a browser that already exited is a no-op', async () => {
  const child = await standIn()
  child.kill('SIGTERM')
  await new Promise((resolve) => child.once('exit', resolve))
  assert.equal(await stopChrome(child, { port: 1 }), 'exited')
})
