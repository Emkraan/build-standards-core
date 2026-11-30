// The shared QR timer for the pairing codes (DESIGN.md 12.77 and 12.108). The link is drawn as a vector image and counted down here. It is never kept in
// state, stored, logged or put in a URL, the QR clears when the time is up, on request, or when the page goes away.
import { useEffect, useRef, useState } from 'react'

export function usePairQr() {
  const [svg, setSvg] = useState<string | null>(null)
  const [left, setLeft] = useState(0)
  const timer = useRef<number | null>(null)
  const stop = () => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = null
  }
  const clear = () => {
    stop()
    setSvg(null)
    setLeft(0)
  }
  useEffect(() => stop, [])
  const show = async (link: string, seconds: number) => {
    const { default: qrcode } = await import('qrcode-generator')
    const qr = qrcode(0, 'M')
    qr.addData(link)
    qr.make()
    setSvg(qr.createSvgTag({ cellSize: 5, margin: 4, scalable: true }))
    setLeft(seconds)
    stop()
    timer.current = window.setInterval(() => {
      setLeft((n) => {
        if (n <= 1) {
          window.setTimeout(clear, 0)
          return 0
        }
        return n - 1
      })
    }, 1000)
  }
  return { svg, left, show, clear }
}
