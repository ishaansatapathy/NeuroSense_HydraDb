import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import GestureGlyph from './GestureGlyph'
import { GESTURE_LIST } from '../config/gestures'

const draw = (id: string) => renderToStaticMarkup(<GestureGlyph gesture={id} />)

describe('GestureGlyph', () => {
  it('draws every gesture as a labelled SVG with no emoji', () => {
    for (const g of GESTURE_LIST) {
      const svg = draw(g.id)
      expect(svg).toContain(`aria-label="${g.label}"`)
      expect(svg).toMatch(/<(polyline|line)/)
      expect(svg).not.toMatch(/\p{Extended_Pictographic}/u)
      expect(svg).not.toContain('NaN')
    }
  })

  it('shows different shapes for poses that differ only in how far the fingers bend', () => {
    const shapes = new Set(['fist', 'half_fist', 'claw', 'open_hand'].map(draw).map(s => s.replace(/aria-label="[^"]*"/, '')))
    expect(shapes.size).toBe(4)
  })

  it('falls back to a neutral dot for an unknown id', () => {
    expect(draw('not_a_pose')).toContain('<circle')
  })
})
