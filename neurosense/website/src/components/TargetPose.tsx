/**
 * The session's "match this" drawing.
 *
 *  - Dotted grey: the target pose. A finger turns yellow once the camera sees it in place (the twin's flags),
 *    and the whole target turns yellow when the pose passes.
 *  - Solid, moving: a demonstration that goes from a start position to the target and back, so the patient sees
 *    the movement, not just the end point. Fingers that should bend are violet, fingers that should be straight
 *    are light. With "reduce motion" set, the demonstration stands still at the target.
 *  - Arm exercises: a figure with the start position dashed, the target dotted, an arrow along the movement and
 *    its angle.
 *
 * Hand shapes come from handModel.targetBend, the same numbers the 3D twin and the matcher use.
 */
import { useId, useSyncExternalStore } from 'react'
import type { Gesture } from '../config/gestures'
import { targetBend, type Bend } from '../lib/handModel'
import { PALM_PATH, KNUCKLES, handChains, restBend, fmtPts, type Pt } from '../lib/poseDrawing'
import type { FingerFlag } from './HandTwin3D'

const YELLOW = '#facc15'
const TARGET_GREY = 'rgba(212,212,216,0.55)'
const BEND_COLOR = '#c4b5fd'
const STRAIGHT_COLOR = '#e4e4e7'
const BODY = 'rgba(161,161,170,0.55)'

/** One demonstration cycle: move to the target, hold, move back, pause. */
const CYCLE = {
  dur: '4.8s',
  keyTimes: '0;0.32;0.68;0.9;1',
  keySplines: '0.45 0 0.2 1;0 0 1 1;0.45 0 0.2 1;0 0 1 1',
}

const reducedQuery = '(prefers-reduced-motion: reduce)'
function subscribeReduced(cb: () => void) {
  if (typeof window === 'undefined' || !window.matchMedia) return () => {}
  const m = window.matchMedia(reducedQuery)
  m.addEventListener('change', cb)
  return () => m.removeEventListener('change', cb)
}
const getReduced = () => typeof window !== 'undefined' && !!window.matchMedia?.(reducedQuery).matches

/** Animates a polyline (or anything with `points`) from `from` to `to` and back, in step with the cycle. */
function Cycle({ attr, from, to }: { attr: string; from: string; to: string }) {
  return (
    <animate
      attributeName={attr}
      values={`${from};${to};${to};${from};${from}`}
      keyTimes={CYCLE.keyTimes}
      keySplines={CYCLE.keySplines}
      calcMode="spline"
      dur={CYCLE.dur}
      repeatCount="indefinite"
    />
  )
}

// ---- hand -------------------------------------------------------------------------------------------------

function HandTarget({ gesture, target, flags, aligned, still }: {
  gesture: Gesture
  target: Bend
  flags: FingerFlag[] | null
  aligned: boolean
  still: boolean
}) {
  const goal = handChains(gesture, target)
  const start = handChains(gesture, restBend(target))
  const tracking = !!flags
  return (
    <svg viewBox="2 0 42 48" className="w-full h-full" role="img" aria-hidden="true">
      <g fill="none" strokeLinecap="round" strokeLinejoin="round">
        <path d={PALM_PATH} stroke={aligned ? YELLOW : TARGET_GREY} strokeWidth={0.9} strokeDasharray="1.1 1.4" />
        {/* target fingers */}
        {goal.map((pts, i) => {
          const ok = aligned || flags?.[i] === 'ok'
          return (
            <polyline
              key={`t${i}`}
              points={fmtPts(pts)}
              stroke={ok ? YELLOW : TARGET_GREY}
              strokeWidth={ok ? 2.4 : 1.6}
              strokeDasharray={ok ? undefined : '0.1 2.1'}
              style={{ transition: 'stroke 200ms' }}
            />
          )
        })}
        {/* demonstration: fades back once the camera is tracking, so the yellow feedback stays visible */}
        <g opacity={aligned ? 0 : tracking ? 0.55 : 0.95} style={{ transition: 'opacity 300ms' }}>
          {goal.map((pts, i) => {
            const to = fmtPts(pts)
            return (
              <polyline
                key={`d${i}`}
                points={to}
                stroke={target[i] >= 0.3 ? BEND_COLOR : STRAIGHT_COLOR}
                strokeWidth={1.5}
              >
                {!still && <Cycle attr="points" from={fmtPts(start[i])} to={to} />}
              </polyline>
            )
          })}
        </g>
        {KNUCKLES.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={0.75} fill={TARGET_GREY} stroke="none" />
        ))}
      </g>
    </svg>
  )
}

// ---- arm --------------------------------------------------------------------------------------------------

const SHOULDER: Pt = [76, 36]
const REST_ARM: [Pt, Pt, Pt] = [SHOULDER, [79, 56], [81, 75]]

type ArmSpec = {
  arm: [Pt, Pt, Pt]
  /** Movement arrow (an SVG path ending where the arrowhead points) and the angle label beside it. */
  arc?: string
  angle?: { text: string; at: Pt }
}

const ARM_SPECS: Record<string, ArmSpec> = {
  arm_raise: {
    arm: [SHOULDER, [77, 16], [78, -4]],
    arc: 'M84 70 A35 35 0 0 0 82 1',
    angle: { text: '180°', at: [104, 38] },
  },
  shoulder_abduct: {
    arm: [SHOULDER, [96, 36], [115, 36]],
    arc: 'M82.7 65.2 A30 30 0 0 0 106 36',
    angle: { text: '90°', at: [96, 60] },
  },
  elbow_flex: {
    arm: [SHOULDER, [79, 56], [88, 40]],
    arc: 'M80.1 66.9 A11 11 0 0 0 84.4 46.4',
    angle: { text: '~140°', at: [92, 62] },
  },
  wrist_circle: {
    arm: [SHOULDER, [79, 56], [96, 58]],
  },
}

function ArmTarget({ gesture, aligned, still }: { gesture: Gesture; aligned: boolean; still: boolean }) {
  const id = useId().replace(/:/g, '')
  const spec = ARM_SPECS[gesture] ?? ARM_SPECS.wrist_circle
  const goal = fmtPts(spec.arm)
  const rest = fmtPts(REST_ARM)
  const moves = gesture !== 'wrist_circle'
  const [wx, wy] = spec.arm[2]
  const circle = `M${wx + 7} ${wy} A7 7 0 1 1 ${wx + 6.9} ${wy - 1.2}`
  return (
    <svg viewBox="0 -10 124 128" className="w-full h-full" role="img" aria-hidden="true">
      <defs>
        <marker id={`${id}-head`} viewBox="0 0 10 10" refX="6" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill={BEND_COLOR} />
        </marker>
      </defs>
      <g fill="none" strokeLinecap="round" strokeLinejoin="round">
        {/* body */}
        <g stroke={BODY} strokeWidth={2}>
          <circle cx={60} cy={21} r={9} />
          <line x1={60} y1={30} x2={60} y2={35} />
          <path d="M44 36 L76 36 M60 35 L60 74 M50 74 L70 74 M52 74 L47 110 M68 74 L73 110" />
          <polyline points="44,36 41,56 39,75" />
        </g>
        {/* start position */}
        {moves && <polyline points={rest} stroke={TARGET_GREY} strokeWidth={1.4} strokeDasharray="3 3" />}
        {/* target */}
        <polyline
          points={goal}
          stroke={aligned ? YELLOW : TARGET_GREY}
          strokeWidth={aligned ? 4 : 2.2}
          strokeDasharray={aligned ? undefined : '0.1 4'}
          style={{ transition: 'stroke 200ms' }}
        />
        {/* movement arrow and angle */}
        {spec.arc && (
          <path d={spec.arc} stroke={BEND_COLOR} strokeWidth={1.3} strokeDasharray="2.5 2.5" markerEnd={`url(#${id}-head)`} opacity={0.85} />
        )}
        {spec.angle && (
          <text x={spec.angle.at[0]} y={spec.angle.at[1]} fill={BEND_COLOR} stroke="none" fontSize={8} fontWeight={600} fontFamily="inherit">
            {spec.angle.text}
          </text>
        )}
        {!moves && (
          <path d={circle} stroke={BEND_COLOR} strokeWidth={1.3} strokeDasharray="2.5 2.5" markerEnd={`url(#${id}-head)`} />
        )}
        {/* demonstration, hidden once the pose passes so the yellow target shows */}
        <g opacity={aligned ? 0 : 1} style={{ transition: 'opacity 300ms' }}>
        <polyline points={goal} stroke={BEND_COLOR} strokeWidth={3}>
          {moves && !still && <Cycle attr="points" from={rest} to={goal} />}
        </polyline>
        <circle cx={wx} cy={wy} r={3.2} fill={BEND_COLOR} stroke="none">
          {moves && !still && (
            <>
              <Cycle attr="cx" from={String(REST_ARM[2][0])} to={String(wx)} />
              <Cycle attr="cy" from={String(REST_ARM[2][1])} to={String(wy)} />
            </>
          )}
          {!moves && !still && (
            <animateMotion dur="3s" repeatCount="indefinite" path="M7 0 A7 7 0 1 1 6.99 -0.4" />
          )}
        </circle>
        </g>
      </g>
    </svg>
  )
}

// ---- panel ------------------------------------------------------------------------------------------------

function Swatch({ color, dotted, label }: { color: string; dotted?: boolean; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <svg viewBox="0 0 16 4" className="w-4 h-1" aria-hidden="true">
        <line x1={1} y1={2} x2={15} y2={2} stroke={color} strokeWidth={2.4} strokeLinecap="round"
          strokeDasharray={dotted ? '0.1 3.5' : undefined} />
      </svg>
      {label}
    </span>
  )
}

export default function TargetPose({ gesture, instruction, flags = null, aligned = false }: {
  gesture: Gesture
  instruction: string
  flags?: FingerFlag[] | null
  aligned?: boolean
}) {
  const still = useSyncExternalStore(subscribeReduced, getReduced, () => false)
  const target = targetBend(gesture)
  return (
    <figure className="w-full flex flex-col items-center gap-3" aria-label={instruction}>
      {/* keyed by pose so the demonstration restarts from the start position on every new pose */}
      <div key={gesture} className="w-full max-w-64 aspect-square">
        {target
          ? <HandTarget gesture={gesture} target={target} flags={flags} aligned={aligned} still={still} />
          : <ArmTarget gesture={gesture} aligned={aligned} still={still} />}
      </div>
      <figcaption className="text-center text-sm font-medium text-foreground/80 leading-snug px-2">{instruction}</figcaption>
      <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-[10px] text-foreground/40">
        <Swatch color={TARGET_GREY} dotted label="Target" />
        {target
          ? <><Swatch color={BEND_COLOR} label="Bend" /><Swatch color={STRAIGHT_COLOR} label="Keep straight" /></>
          : <Swatch color={BEND_COLOR} label="Movement" />}
        <Swatch color={YELLOW} label="In place" />
      </div>
    </figure>
  )
}
