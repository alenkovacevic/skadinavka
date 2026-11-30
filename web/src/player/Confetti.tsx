import { useEffect, useRef } from 'react'

const COLORS = ['#2447d6', '#e4483b', '#f2b632', '#1f9d6b', '#8a4fd8', '#16181d']
const DURATION = 4200 // ms until the last pieces have fallen out of view

interface Piece {
  x: number; y: number; vx: number; vy: number
  w: number; h: number; rot: number; vr: number; tilt: number; color: string
}

/** Full-screen confetti burst over the page; renders nothing for reduced motion. */
export function Confetti({ onDone }: { onDone?: () => void }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      onDone?.()
      return
    }
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const resize = () => {
      canvas.width = window.innerWidth * dpr
      canvas.height = window.innerHeight * dpr
    }
    resize()
    window.addEventListener('resize', resize)

    const W = () => window.innerWidth
    const H = () => window.innerHeight
    const count = Math.round(Math.min(220, Math.max(110, W() / 6)))
    const pieces: Piece[] = Array.from({ length: count }, (_, k) => {
      // two bursts from the lower corners plus a shower from the top
      const side = k % 3
      if (side === 2) {
        return {
          x: Math.random() * W(), y: -20 - Math.random() * H() * 0.6,
          vx: (Math.random() - 0.5) * 1.5, vy: 1 + Math.random() * 2,
          w: 6 + Math.random() * 6, h: 8 + Math.random() * 8,
          rot: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 0.3,
          tilt: Math.random() * Math.PI * 2, color: COLORS[k % COLORS.length],
        }
      }
      const angle = 0.25 + Math.random() * 0.5 // radians above the horizon, towards the middle
      const speed = 13 + Math.random() * 9
      const dirX = side === 0 ? 1 : -1
      return {
        x: side === 0 ? 0 : W(), y: H() * 0.8,
        vx: Math.cos(angle) * speed * dirX * 0.7, vy: -Math.sin(angle) * speed - 6,
        w: 6 + Math.random() * 6, h: 8 + Math.random() * 8,
        rot: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 0.3,
        tilt: Math.random() * Math.PI * 2, color: COLORS[k % COLORS.length],
      }
    })

    let raf = 0
    const start = performance.now()
    let last = start
    const frame = (now: number) => {
      const dt = Math.min(2.5, (now - last) / 16.7)
      last = now
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, W(), H())
      for (const p of pieces) {
        p.vy = Math.min(p.vy + 0.32 * dt, 5.5)
        p.vx *= Math.pow(0.985, dt)
        p.x += p.vx * dt + Math.sin(p.tilt) * 0.6
        p.y += p.vy * dt
        p.rot += p.vr * dt
        p.tilt += 0.08 * dt
        if (p.y > H() + 30) continue
        ctx.save()
        ctx.translate(p.x, p.y)
        ctx.rotate(p.rot)
        ctx.scale(1, Math.cos(p.tilt))
        ctx.fillStyle = p.color
        ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h)
        ctx.restore()
      }
      if (now - start < DURATION) raf = requestAnimationFrame(frame)
      else onDone?.()
    }
    raf = requestAnimationFrame(frame)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
    }
    // runs once per mount: a new onDone identity must not restart the burst
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return <canvas ref={ref} className="confetti" aria-hidden="true" />
}
