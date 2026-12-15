import { describe, expect, it } from 'vitest'
import { GESTURE_IDS, GESTURE_MESSAGES } from '../config/gestures'
import { coachText, fingerName } from './coachText'
import { FINGERS } from './handModel'
import { buildI18nValue, LANGUAGES } from './i18n'
import type { CoachSay } from './twinCoach'

const UI_KEYS = ['getReady', 'heldPlusOne', 'holdLonger', 'matchPose', 'breathe', 'moodCalm', 'moodStrained',
  'moodFrustrated', 'mood'] as const
const COACH: CoachSay[] = [
  { key: 'showHand' }, { key: 'moveSlowly' }, { key: 'bendMore', finger: 'ring' }, { key: 'openMore', finger: 'thumb' },
  { key: 'focusOn', finger: 'pinky' }, { key: 'easierPose' }, { key: 'assistOn' }, { key: 'slower' }, { key: 'levelUp' },
]

describe('languages', () => {
  it('include the nine Indian languages Eleven v3 speaks, each with a speech locale', () => {
    const codes = LANGUAGES.map(l => l.code)
    for (const c of ['hi', 'ta', 'te', 'bn', 'mr', 'gu', 'kn', 'ml', 'pa', 'ur']) expect(codes).toContain(c)
    for (const l of LANGUAGES) expect(l.speech).toMatch(/^[a-z]{2}-[A-Z]{2}$/)
    expect(new Set(codes).size).toBe(codes.length)
  })

  it.each(LANGUAGES.map(l => l.code))('%s has every screen text and every pose instruction', lang => {
    const v = buildI18nValue(lang, () => {})
    for (const k of UI_KEYS) expect(v.t(k)?.trim()).toBeTruthy()
    for (const g of GESTURE_IDS) {
      expect(v.gestureMsg(g)?.trim()).toBeTruthy()
      if (lang !== 'en') expect(v.gestureMsg(g)).not.toBe(GESTURE_MESSAGES[g]) // really translated
    }
  })

  it.each(LANGUAGES.map(l => l.code))('%s coach lines fill in the finger name', lang => {
    for (const say of COACH) {
      const line = coachText(lang, say)
      expect(line.trim()).toBeTruthy()
      expect(line).not.toContain('{finger}')
      if ('finger' in say) expect(line).toContain(fingerName(lang, say.finger))
    }
    for (const f of FINGERS) expect(fingerName(lang, f).trim()).toBeTruthy()
  })
})
