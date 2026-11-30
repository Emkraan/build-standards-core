// A static QR of a public link (the certificate trust page). It carries no secret, so unlike the pairing codes it has no timer and may stay on screen.
import { useEffect, useState } from 'react'

export default function TrustQr({ value, label }: { value: string; label: string }) {
  const [svg, setSvg] = useState('')
  useEffect(() => {
    let live = true
    void import('qrcode-generator').then(({ default: qrcode }) => {
      const qr = qrcode(0, 'M')
      qr.addData(value)
      qr.make()
      if (live) setSvg(qr.createSvgTag({ cellSize: 5, margin: 4, scalable: true }))
    })
    return () => {
      live = false
    }
  }, [value])
  return (
    <figure className="trust-qr">
      <div role="img" aria-label={label} className="pair-qr-img" dangerouslySetInnerHTML={{ __html: svg }} />
      <figcaption>{label}</figcaption>
    </figure>
  )
}
