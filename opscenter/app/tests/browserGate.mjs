// Shared gate for the browser tests (axe, live actions).
// A browser test may skip only on a machine that was never given a browser, such as a laptop with no
// Chrome. In CI (CI=true) it never skips, and when CHROME_BIN is set it never skips either, so a
// missing dist/ or a CHROME_BIN that points at nothing fails the run instead of passing silently.
// A browser that exists but cannot start fails inside the test (the DevTools connection times out).
import { existsSync } from 'node:fs'
import { join } from 'node:path'

export function browserGate({ chrome, dist }) {
  // Never open a browser on a developer's desktop by accident: locally the suite runs only when asked for (OPSCENTER_BROWSER_TESTS=1, with CHROME_BIN
  // pointing at a headless capable Chrome or Chromium). CI always runs it.
  const ci0 = process.env.CI === 'true' || process.env.CI === '1'
  if (!ci0 && process.env.OPSCENTER_BROWSER_TESTS !== '1') return 'browser tests run on CI; set OPSCENTER_BROWSER_TESTS=1 to run them here'
  const problem = !existsSync(join(dist, 'index.html'))
    ? 'dist/ is missing, run npm run build first'
    : !existsSync(chrome)
      ? process.env.CHROME_BIN
        ? `CHROME_BIN points at ${chrome}, which does not exist`
        : 'Chrome is not installed (set CHROME_BIN)'
      : ''
  if (!problem) return false
  const ci = process.env.CI === 'true' || process.env.CI === '1'
  if (ci || process.env.CHROME_BIN) throw new Error(`browser tests cannot run: ${problem}`)
  return problem
}

// Chrome flags shared by the browser tests. The sandbox stays on unless the runner cannot give
// Chrome user namespaces (Ubuntu 24.04 restricts them), which the workflow states with CHROME_NO_SANDBOX=1.
export function chromeArgs({ port, profile }) {
  return [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    ...(process.env.CHROME_NO_SANDBOX === '1' ? ['--no-sandbox'] : []),
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profile}`,
    '--window-size=1440,1000',
    'about:blank',
  ]
}

// Stops the Chrome a test started, so the browser removes what it made on the way up. On macOS Chrome
// clones its whole app bundle into a code_sign_clone folder at every launch and deletes it only on a
// normal exit, so a SIGKILL leaks a full copy of the app per run, and SIGTERM leaks it too. The order is:
// Browser.close over the DevTools socket, wait for the exit (a browser that has been up a few seconds took
// from 0.1 to 11 seconds to quit, so the wait is 20), SIGTERM, wait, SIGKILL as the last resort. It signals only the pid
// the test spawned (or its process group, when the test spawned it detached and passes group: true),
// never a process found by name. It returns how far it had to go: 'exited', 'closed', 'sigterm' or 'sigkill'.
export async function stopChrome(child, { port, group = false, closeMs = 20000, termMs = 2000, killMs = 2000 } = {}) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return 'exited'
  const gone = () => child.exitCode !== null || child.signalCode !== null
  const exited = new Promise((resolve) => child.once('exit', resolve))
  const within = (ms) =>
    new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), ms)
      exited.then(() => {
        clearTimeout(timer)
        resolve(true)
      })
    })
  if (port) await browserClose(port).catch(() => {})
  if (gone() || (await within(closeMs))) return 'closed'
  signal(child, group, 'SIGTERM')
  if (gone() || (await within(termMs))) return 'sigterm'
  signal(child, group, 'SIGKILL')
  await within(killMs)
  return 'sigkill'
}

function signal(child, group, name) {
  try {
    if (group) process.kill(-child.pid, name)
    else child.kill(name)
  } catch {
    // The process is already gone, or the group could not be signalled: the caller escalates or returns.
    try {
      child.kill(name)
    } catch {}
  }
}

// Asks the browser itself (not a page) to quit, through the websocket that /json/version names.
async function browserClose(port, timeoutMs = 3000) {
  const info = await (await fetch(`http://127.0.0.1:${port}/json/version`, { signal: AbortSignal.timeout(timeoutMs) })).json()
  const ws = new WebSocket(info.webSocketDebuggerUrl)
  await new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer)
      resolve()
    }
    const timer = setTimeout(done, timeoutMs)
    ws.addEventListener('open', () => ws.send(JSON.stringify({ id: 1, method: 'Browser.close' })))
    ws.addEventListener('message', done)
    ws.addEventListener('close', done)
    ws.addEventListener('error', done)
  })
  try {
    ws.close()
  } catch {}
}
