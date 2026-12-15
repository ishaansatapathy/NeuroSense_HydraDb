/**
 * A small line drawing of a pose's target, used in place of emoji on exercise cards and chips.
 *
 * Hand poses are drawn from the same per-finger bend the 3D twin's ghost uses (targetBend), so the card shows
 * what the session will ask for: Fist, Half Fist and Claw look different because their bends differ.
 * Arm exercises get a stick figure. Everything is drawn in currentColor, so the glyph takes the text colour.
 */
import type { Gesture } from '../config/gestures'
import { GESTURE_LIST } from '../config/gestures'
import { targetBend, type Bend } from '../lib/handModel'
import { PALM_PATH, KNUCKLES, handChains, fmtPts } from '../lib/poseDrawing'

function HandPose({ gesture, bend }: { gesture: Gesture; bend: Bend }) {
  return (
    <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
      <path d={PALM_PATH} strokeWidth={1.8} opacity={0.6} />
      {handChains(gesture, bend).map((pts, i) => (
        <polyline key={i} points={fmtPts(pts)} strokeWidth={2.6} />
      ))}
      {KNUCKLES.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r={1.1} fill="currentColor" stroke="none" opacity={0.6} />
      ))}
    </g>
  )
}

/** Stick figure with shoulders at (19,17) and (29,17). The working arm is drawn bright, the other one faint. */
function ArmPose({ gesture }: { gesture: Gesture }) {
  const arm = (() => {
    switch (gesture) {
      case 'arm_raise':
        return <polyline points="29,17 31,9.5 32.5,2.5" />
      case 'shoulder_abduct':
        return <polyline points="29,17 36,17 43,17" />
      case 'elbow_flex':
        return <polyline points="29,17 33,25 37.5,16" />
      default: // wrist_circle: arm forward, circular arrow round the wrist
        return (
          <>
            <polyline points="29,17 34,21 38,21" />
            <path d="M43 18.5 A4 4 0 1 1 39 17" />
            <polygon points="39,14.6 39.1,19.4 36.3,16.8" fill="currentColor" stroke="none" />
          </>
        )
    }
  })()
  const otherArm = gesture === 'shoulder_abduct' ? '19,17 12,17 5,17' : '19,17 17,25 16.5,32'
  return (
    <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.4}>
      <circle cx={24} cy={9} r={3.6} strokeWidth={2} />
      <line x1={19} y1={17} x2={29} y2={17} />
      <line x1={24} y1={13} x2={24} y2={32} />
      <polyline points="17.5,45 24,32 30.5,45" />
      <polyline points={otherArm} opacity={0.5} />
      {arm}
    </g>
  )
}

const LABEL: Record<string, string> = Object.fromEntries(GESTURE_LIST.map(g => [g.id, g.label]))

export default function GestureGlyph({
  gesture,
  className = 'w-8 h-8',
  title,
}: {
  gesture: Gesture | string
  className?: string
  title?: string
}) {
  const g = gesture as Gesture
  const bend = targetBend(g)
  const label = title ?? LABEL[g] ?? String(gesture)
  const isKnown = g in LABEL
  return (
    <svg viewBox="0 0 48 48" className={className} role="img" aria-label={label}>
      {!isKnown ? (
        <circle cx={24} cy={24} r={4} fill="currentColor" opacity={0.5} />
      ) : bend ? (
        <HandPose gesture={g} bend={bend} />
      ) : (
        <ArmPose gesture={g} />
      )}
    </svg>
  )
}
