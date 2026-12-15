/**
 * Movement suggestions from what the twin measured: which fingers kept lagging, and which library poses make
 * exactly those fingers work. Personal and measured; the plan model picks an exercise family, this picks the
 * extra moves inside it. Kept between sessions in the browser so the next session's plan can include them.
 */
import { GESTURE_LIST, type Gesture } from '../config/gestures'
import { getPatientId } from './api'
import { FINGERS, type Finger } from './handModel'
import type { CoachSummary } from './twinCoach'

/** Library poses that make each finger move on its own, easiest first. */
export const FINGER_DRILLS: Record<Finger, Gesture[]> = {
  thumb: ['thumb_out', 'thumbs_up', 'pinch_wide', 'lateral_pinch', 'ok_sign'],
  index: ['index_only', 'point', 'pinch_wide', 'pinch', 'tripod_grasp'],
  middle: ['number_two', 'peace_sign', 'tripod_grasp', 'number_three'],
  ring: ['half_fist', 'claw', 'number_three', 'number_four'],
  pinky: ['spread_wide', 'shaka', 'number_four', 'rock_on'],
}

export type MoveSuggestion = { finger: Finger; moves: Gesture[] }

/**
 * Up to two lagging fingers, two new moves each. A finger counts as lagging when it was the one furthest off
 * for at least 1.5 s and at least 40% as long as the worst finger. When the coach had to ease poses, start
 * from the easiest drills; otherwise skip the very easiest, which this patient no longer needs.
 */
export function suggestMoves(
  s: CoachSummary,
  planned: Gesture[],
  { perFinger = 2, maxFingers = 2, minMs = 1500 } = {},
): MoveSuggestion[] {
  const worst = Math.max(...s.fingerTroubleMs)
  if (!(worst >= minMs)) return []
  const lagging = FINGERS.map((finger, i) => ({ finger, ms: s.fingerTroubleMs[i] }))
    .filter(x => x.ms >= Math.max(minMs, worst * 0.4))
    .sort((a, b) => b.ms - a.ms)
    .slice(0, maxFingers)
  const used = new Set<Gesture>(planned)
  const struggled = s.easedPoses.length > 0
  return lagging
    .map(({ finger }) => {
      const pool = struggled ? FINGER_DRILLS[finger] : FINGER_DRILLS[finger].slice(1)
      const moves = pool.filter(g => !used.has(g)).slice(0, perFinger)
      moves.forEach(g => used.add(g))
      return { finger, moves }
    })
    .filter(x => x.moves.length > 0)
}

/**
 * The server keeps the suggestions per patient (so they follow the patient to any device and the therapist can see
 * them). This browser keeps a copy, under the patient's own key, for when the server cannot be reached.
 */
export type NextMovesRecord = { suggestions: MoveSuggestion[]; at: string }

const MAX_AGE_MS = 14 * 24 * 3600 * 1000
const key = () => `nh_next_moves:${getPatientId()}`

/** Only known fingers and poses survive: the data comes from storage and from the network. */
export function cleanMoves(list: unknown): MoveSuggestion[] {
  if (!Array.isArray(list)) return []
  const known = new Set<string>(GESTURE_LIST.map(g => g.id))
  return list
    .filter((x): x is MoveSuggestion => Boolean(x) && FINGERS.includes(x.finger) && Array.isArray(x.moves))
    .map(x => ({ finger: x.finger, moves: x.moves.filter(g => known.has(g)) }))
    .filter(x => x.moves.length > 0)
}

/** The server's record as suggestions to use now: nothing when there is none or it is older than two weeks. */
export function acceptServerMoves(rec: NextMovesRecord | null): MoveSuggestion[] {
  if (!rec) return []
  const age = Date.now() - Date.parse(rec.at)
  return age <= MAX_AGE_MS ? cleanMoves(rec.suggestions) : [] // a bad date gives NaN, which is refused too
}

export function saveNextMoves(suggestions: MoveSuggestion[]): void {
  try {
    if (suggestions.length) localStorage.setItem(key(), JSON.stringify({ suggestions, at: Date.now() }))
    else localStorage.removeItem(key())
  } catch {
    /* storage blocked: suggestions are still shown on the results screen */
  }
}

/** This browser's copy of the last session's suggestions, if recent. */
export function loadNextMoves(): MoveSuggestion[] {
  try {
    const raw = localStorage.getItem(key())
    if (!raw) return []
    const data = JSON.parse(raw) as { suggestions?: unknown; at?: number }
    if (!data.at || Date.now() - data.at > MAX_AGE_MS) return []
    return cleanMoves(data.suggestions)
  } catch {
    return []
  }
}
