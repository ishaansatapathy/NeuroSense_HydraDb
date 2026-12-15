import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import TargetPose from './TargetPose'
import { GESTURE_LIST, ARM_EXERCISE_IDS } from '../config/gestures'
import { restBend } from '../lib/poseDrawing'

const YELLOW = '#facc15'
/** Just the drawing, without the legend below it (the legend has a yellow swatch of its own). */
const drawing = (html: string) => html.slice(0, html.indexOf('</svg>'))

describe('TargetPose', () => {
  it('draws every pose with its instruction and a moving demonstration', () => {
    for (const g of GESTURE_LIST) {
      const html = renderToStaticMarkup(<TargetPose gesture={g.id} instruction={`do ${g.id}`} />)
      expect(html).toContain(`do ${g.id}`)
      expect(html).not.toContain('NaN')
      expect(html).toMatch(/<animate(Motion)? /)
      expect(drawing(html)).not.toContain(YELLOW) // nothing marked in place before tracking
    }
  })

  it('marks only the fingers the camera sees in place', () => {
    const html = renderToStaticMarkup(
      <TargetPose gesture="peace_sign" instruction="x" flags={['bend', 'ok', 'ok', 'open', 'bend']} />,
    )
    expect(drawing(html).match(new RegExp(`stroke="${YELLOW}"`, 'g'))).toHaveLength(2)
  })

  it('turns the whole target yellow once the pose passes, for hands and arms', () => {
    for (const g of ['fist', ...ARM_EXERCISE_IDS] as const) {
      const html = renderToStaticMarkup(<TargetPose gesture={g} instruction="x" aligned />)
      expect(drawing(html)).toContain(`stroke="${YELLOW}"`)
    }
  })

  it('starts every finger on the other side of its target', () => {
    const target: [number, number, number, number, number] = [0.05, 0.9, 0.5, 0.2, 0.75]
    restBend(target).forEach((r, i) => {
      if (target[i] < 0.3) expect(r).toBeGreaterThan(target[i])
      else expect(r).toBeLessThan(target[i])
    })
  })
})
