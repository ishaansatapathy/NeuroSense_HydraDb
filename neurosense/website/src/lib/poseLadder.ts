/**
 * Progression ladders: a pose the patient keeps doing cleanly is swapped, in the next session's plan, for the next
 * harder pose of the same family. The coach's easing (handModel's easierVariant) is the same ladder walked down
 * inside a session; this walks it up between sessions.
 *
 * "Clean" = held at least once at full level, never eased, in that session. Two clean sessions in a row for a pose
 * (its streak) step it up one rung. A pose that is not practised keeps its streak; one that needs easing loses it.
 */
import type { Gesture } from '../config/gestures'
import type { CoachSummary } from './twinCoach'

/** One rung up, per family. Families: opening, grasp, pinch, thumb, finger isolation, flat palm. */
export const STEP_UP: Partial<Record<Gesture, Gesture>> = {
  relaxed_spread: 'open_hand',
  open_hand: 'spread_wide',
  half_fist: 'claw',
  claw: 'fist',
  pinch_wide: 'pinch',
  pinch: 'tripod_grasp',
  tripod_grasp: 'ok_sign',
  thumb_out: 'thumbs_up',
  thumbs_up: 'shaka',
  number_five: 'number_four',
  number_four: 'number_three',
  number_three: 'number_two',
  number_two: 'index_only',
  flat_hand: 'stop_hand',
}

/** Clean sessions in a row before a pose steps up. */
export const SESSIONS_TO_STEP_UP = 2

export type PoseStreaks = Partial<Record<Gesture, number>>
export type LadderStep = { from: Gesture; to: Gesture }

/**
 * The plan with each mastered pose replaced by the highest rung the patient has earned, without duplicates.
 * Idempotent: a rung just reached has no streak yet, so applying it twice changes nothing more.
 */
export function stepUpPlan(plan: Gesture[], streaks: PoseStreaks): { plan: Gesture[]; steps: LadderStep[] } {
  const out: Gesture[] = []
  const steps: LadderStep[] = []
  for (const g of plan) {
    let cur = g
    const seen = new Set<Gesture>([g])
    while ((streaks[cur] ?? 0) >= SESSIONS_TO_STEP_UP && STEP_UP[cur] && !seen.has(STEP_UP[cur]!)) {
      cur = STEP_UP[cur]!
      seen.add(cur)
    }
    if (cur !== g && !plan.includes(cur) && !out.includes(cur)) {
      out.push(cur)
      steps.push({ from: g, to: cur })
    } else if (!out.includes(g)) {
      out.push(g)
    }
  }
  return { plan: out, steps }
}

/** Streaks after a session: +1 for a clean pose, back to 0 (dropped) for one that needed easing, others kept. */
export function updateStreaks(prev: PoseStreaks, s: Pick<CoachSummary, 'attemptedPoses' | 'cleanPoses'>): PoseStreaks {
  const out: PoseStreaks = { ...prev }
  for (const g of s.attemptedPoses) {
    if (s.cleanPoses.includes(g)) out[g] = Math.min(999, (prev[g] ?? 0) + 1)
    else delete out[g]
  }
  return out
}
