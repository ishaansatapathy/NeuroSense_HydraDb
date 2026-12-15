/**
 * The twin's coach: notices when a movement is not happening and steps in, gently and in order.
 *
 * Inside one pose window (live, ~10 times a second):
 *   hand gone for 2 s                     → "bring your hand into view"   (never counted as a failed attempt)
 *   hand visible but frozen, not matching → "start with a small movement"
 *   moving but one finger is off          → "bend / straighten your <finger> a little more"
 *   matching, or clearly improving        → stays quiet; interrupting progress helps nobody
 *
 * Across repeats of the same pose (decided when each window closes, announced when that pose comes up again):
 *   failed once            → next time it comes round, open with "focus on your <finger>"
 *   failed twice           → assist level 1: an easier pose of the same family where one exists,
 *                            and partial bend earns credit (pass bar 72 → 62)
 *   still failing          → assist level 2: pass bar 54, and the pace slows (said at once: pace is global)
 *   succeeded twice when assisted → step back up a level, eventually to the full pose
 *
 * Arm exercises (scored from the arm pose, lib/armPose.ts) ease the same way across repeats: a lower pass bar, then a
 * slower pace, since they have no easier form. They get no live nudges: those read fingers and the hand's motion.
 * Pure logic: time comes in as an argument, so every rule above is testable without a camera.
 */
import type { Gesture } from '../config/gestures'
import { easierVariant, FINGERS, isArmExercise, weakestFinger, type Bend, type Finger, type Vec3 } from './handModel'

export type CoachSay =
  | { key: 'showHand' }
  | { key: 'moveSlowly' }
  | { key: 'bendMore'; finger: Finger }
  | { key: 'openMore'; finger: Finger }
  | { key: 'focusOn'; finger: Finger }
  | { key: 'easierPose' }
  | { key: 'assistOn' }
  | { key: 'slower' }
  | { key: 'levelUp' }

export type CoachAction =
  | { type: 'say'; say: CoachSay; tone: 'info' | 'warn' | 'success'; speak: boolean }
  | { type: 'slowPace'; factor: number }

export type CoachConfig = {
  /** Pass bar at assist level 0, 1, 2. */
  passBars: [number, number, number]
  graceMs: number
  cooldownMs: number
  noHandMs: number
  stillMs: number
  /** Below this mean landmark speed (hand-lengths per second) the hand counts as not moving. */
  stillSpeed: number
  improveDelta: number
  improveWindowMs: number
  gapToFlag: number
  failsToHint: number
  failsToAssist: number
  failsAtAssistToStepDown: number
  failsAtMaxToSlowAgain: number
  winsToLevelUp: number
  slowFactor: number
  /** A window where the hand was missing this much of the time is not a failed attempt. */
  absentFraction: number
}

export const DEFAULT_COACH: CoachConfig = {
  passBars: [72, 62, 54],
  graceMs: 1500,
  cooldownMs: 6000,
  noHandMs: 2000,
  stillMs: 2500,
  stillSpeed: 0.35,
  improveDelta: 10,
  improveWindowMs: 1500,
  gapToFlag: 0.3,
  failsToHint: 1,
  failsToAssist: 2,
  failsAtAssistToStepDown: 1,
  failsAtMaxToSlowAgain: 2,
  winsToLevelUp: 2,
  slowFactor: 1.25,
  absentFraction: 0.5,
}

/**
 * `announce` holds a change decided when a pose's window closed, to be said when that pose next comes up:
 * the next pose on screen is usually a different one, and "an easier version of this pose" must not
 * point at the wrong pose.
 */
type PoseRecord = {
  fails: number
  wins: number
  level: 0 | 1 | 2
  /** Counted windows this session (out-of-view ones are not attempts). */
  attempts: number
  /** Holds at full level this session. */
  cleanWins: number
  /** Needed easing at any point this session, including starting eased. */
  everEased: boolean
  weakFinger: Finger | null
  announce: 'easierPose' | 'assistOn' | 'levelUp' | null
}

type Window = {
  original: Gesture
  start: number
  lastT: number
  absentMs: number
  noHandSince: number | null
  stillSince: number | null
  matchHist: { t: number; m: number }[]
  prevHand: Vec3[] | null
  speed: number
  weakMs: number[]
}

/** Assist level per pose, for poses that are eased (1 = easier form and lower bar, 2 = lower bar still). */
export type PoseLevels = Partial<Record<Gesture, 1 | 2>>

export type CoachSummary = {
  nudges: number
  easedPoses: Gesture[]
  slowdowns: number
  levelUps: number
  /** Per finger, thumb to pinky: time it was the finger furthest off target, over the whole session. */
  fingerTroubleMs: [number, number, number, number, number]
  /** Planned poses with at least one counted attempt this session. */
  attemptedPoses: Gesture[]
  /** Of those, the ones held at full level and never eased: what the progression ladder counts. */
  cleanPoses: Gesture[]
}

export class TwinCoach {
  private records = new Map<Gesture, PoseRecord>()
  private win: Window | null = null
  private lastSayAt = -Infinity
  private nudges = 0
  private eased = new Set<Gesture>()
  private slowdowns = 0
  private levelUps = 0
  private trouble: [number, number, number, number, number] = [0, 0, 0, 0, 0]
  private readonly cfg: CoachConfig

  /**
   * `carried`: the assist level each pose ended the last session at (see poseLevels()), so a pose the patient
   * needed eased yesterday starts eased today instead of failing twice more first. Two successes still step it up.
   */
  constructor(cfg: Partial<CoachConfig> = {}, carried: PoseLevels = {}) {
    this.cfg = { ...DEFAULT_COACH, ...cfg }
    for (const [g, level] of Object.entries(carried) as [Gesture, number][]) {
      if (level !== 1 && level !== 2) continue
      const r = this.rec(g)
      r.level = level
      r.everEased = true
    }
  }

  /** Poses still eased at the end of the session, to carry into the next one. Full-level poses are left out. */
  poseLevels(): PoseLevels {
    const out: PoseLevels = {}
    for (const [g, r] of this.records) if (r.level > 0) out[g] = r.level as 1 | 2
    return out
  }

  private rec(g: Gesture): PoseRecord {
    let r = this.records.get(g)
    if (!r) {
      r = { fails: 0, wins: 0, level: 0, attempts: 0, cleanWins: 0, everEased: false, weakFinger: null, announce: null }
      this.records.set(g, r)
    }
    return r
  }

  level(original: Gesture): 0 | 1 | 2 {
    return this.records.get(original)?.level ?? 0
  }

  /** The pose to show for a planned pose: its easier form while assisted, if it has one. */
  resolve(original: Gesture): Gesture {
    return this.level(original) >= 1 ? (easierVariant(original) ?? original) : original
  }

  passBar(original: Gesture): number {
    return this.cfg.passBars[this.level(original)]
  }

  summary(): CoachSummary {
    return {
      nudges: this.nudges, easedPoses: [...this.eased], slowdowns: this.slowdowns, levelUps: this.levelUps,
      fingerTroubleMs: [...this.trouble] as CoachSummary['fingerTroubleMs'],
      attemptedPoses: [...this.records].filter(([, r]) => r.attempts > 0).map(([g]) => g),
      cleanPoses: [...this.records].filter(([, r]) => r.cleanWins > 0 && !r.everEased).map(([g]) => g),
    }
  }

  private say(t: number, say: CoachSay, tone: 'info' | 'warn' | 'success', speak: boolean): CoachAction {
    this.lastSayAt = t
    return { type: 'say', say, tone, speak }
  }

  private canSay(t: number): boolean {
    return t - this.lastSayAt >= this.cfg.cooldownMs
  }

  /** A pose window opens. `original` is the planned pose, before any easing. */
  startWindow(original: Gesture, t: number): CoachAction[] {
    this.win = {
      original, start: t, lastT: t, absentMs: 0, noHandSince: null, stillSince: null,
      matchHist: [], prevHand: null, speed: 1, weakMs: [0, 0, 0, 0, 0],
    }
    const r = this.rec(original)
    if (r.announce) {
      const key = r.announce
      r.announce = null
      return [this.say(t, { key }, key === 'levelUp' ? 'success' : 'warn', true)]
    }
    if (r.level === 0 && r.fails >= this.cfg.failsToHint && r.weakFinger) {
      return [this.say(t, { key: 'focusOn', finger: r.weakFinger }, 'info', false)]
    }
    return []
  }

  /**
   * One live sample. `hand` is the live hand in hand space (for motion), `gaps` is target minus live bend.
   */
  tick(s: { t: number; handPresent: boolean; match: number; hand: Vec3[] | null; gaps: Bend | null }): CoachAction[] {
    const w = this.win
    if (!w) return []
    const cfg = this.cfg
    const dt = Math.max(0, Math.min(250, s.t - w.lastT))
    w.lastT = s.t
    if (isArmExercise(w.original)) {
      // only bookkeeping: time out of view must not count as a failed attempt
      if (!s.handPresent) w.absentMs += dt
      return []
    }

    if (!s.handPresent) {
      w.absentMs += dt
      w.noHandSince ??= s.t
      w.stillSince = null
      w.prevHand = null
      w.matchHist = []
      if (s.t - w.noHandSince >= cfg.noHandMs && this.canSay(s.t)) {
        return [this.say(s.t, { key: 'showHand' }, 'warn', true)]
      }
      return []
    }
    w.noHandSince = null

    if (s.hand && w.prevHand && dt > 0) {
      let d = 0
      for (let i = 0; i < s.hand.length; i++) {
        const a = s.hand[i]
        const b = w.prevHand[i]
        d += Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
      }
      const speed = d / s.hand.length / (dt / 1000)
      w.speed = w.speed * 0.8 + speed * 0.2
    }
    w.prevHand = s.hand

    w.matchHist.push({ t: s.t, m: s.match })
    while (w.matchHist.length && s.t - w.matchHist[0].t > cfg.improveWindowMs) w.matchHist.shift()

    const weak = s.gaps ? weakestFinger(s.gaps, cfg.gapToFlag) : null
    if (weak) w.weakMs[FINGERS.indexOf(weak.finger)] += dt

    if (s.t - w.start < cfg.graceMs) return []
    if (s.match >= this.passBar(w.original)) {
      w.stillSince = null
      return []
    }
    const low = Math.min(...w.matchHist.map(h => h.m))
    if (s.match - low >= cfg.improveDelta) return []

    if (w.speed < cfg.stillSpeed) w.stillSince ??= s.t
    else w.stillSince = null
    if (w.stillSince !== null && s.t - w.stillSince >= cfg.stillMs && this.canSay(s.t)) {
      w.stillSince = s.t
      this.nudges++
      return [this.say(s.t, { key: 'moveSlowly' }, 'info', true)]
    }

    if (weak && this.canSay(s.t)) {
      this.nudges++
      return [this.say(s.t, { key: weak.gap > 0 ? 'bendMore' : 'openMore', finger: weak.finger }, 'info', false)]
    }
    return []
  }

  /** The pose window closes. `scored` = the pose was held long enough at the current pass bar. */
  endWindow(s: { t: number; scored: boolean }): CoachAction[] {
    const w = this.win
    this.win = null
    if (!w) return []
    const cfg = this.cfg
    const r = this.rec(w.original)
    const length = Math.max(1, s.t - w.start)
    if (!s.scored && w.absentMs / length >= cfg.absentFraction) return []
    r.attempts += 1

    for (let i = 0; i < 5; i++) this.trouble[i] += w.weakMs[i]
    const worst = w.weakMs.indexOf(Math.max(...w.weakMs))
    if (w.weakMs[worst] > 0) r.weakFinger = FINGERS[worst]

    if (s.scored) {
      r.fails = 0
      if (r.level === 0) r.cleanWins += 1
      if (r.level > 0) {
        r.wins += 1
        if (r.wins >= cfg.winsToLevelUp) {
          r.level = (r.level - 1) as 0 | 1
          r.wins = 0
          r.announce = 'levelUp'
          this.levelUps++
        }
      }
      return []
    }

    r.wins = 0
    r.fails += 1
    if (r.level === 0 && r.fails >= cfg.failsToAssist) {
      r.level = 1
      r.everEased = true
      r.fails = 0
      r.announce = easierVariant(w.original) ? 'easierPose' : 'assistOn'
      this.eased.add(w.original)
      return []
    }
    if (r.level === 1 && r.fails >= cfg.failsAtAssistToStepDown) {
      r.level = 2
      r.fails = 0
      this.slowdowns++
      return [{ type: 'slowPace', factor: cfg.slowFactor }, this.say(s.t, { key: 'slower' }, 'warn', true)]
    }
    if (r.level === 2 && r.fails >= cfg.failsAtMaxToSlowAgain) {
      r.fails = 0
      this.slowdowns++
      return [{ type: 'slowPace', factor: cfg.slowFactor }, this.say(s.t, { key: 'slower' }, 'warn', true)]
    }
    return []
  }
}
