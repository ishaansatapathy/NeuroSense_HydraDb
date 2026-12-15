/**
 * The 3D hand twin. The target pose is a grey dotted outline; the patient's own hand is a solid jointed hand
 * that follows the camera, and each finger lights up yellow once it sits where the outline wants it.
 * Loaded lazily, since three.js is large.
 */
import { Component, useEffect, useLayoutEffect, useMemo, useRef, type ReactNode, type RefObject } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { ContactShadows, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { HAND_EDGES } from '../lib/gestureFromLandmarks'
import type { Vec3 } from '../lib/handModel'

export type FingerFlag = 'ok' | 'bend' | 'open'

/** Which finger a landmark belongs to: -1 wrist, 0 thumb … 4 pinky. */
const fingerOf = (i: number) => (i === 0 ? -1 : Math.floor((i - 1) / 4))
/** Palm cross-links (5-9, 9-13, 13-17) belong to no finger. */
const edgeFinger = ([a, b]: [number, number]) => (a !== 0 && fingerOf(a) !== fingerOf(b) ? -1 : fingerOf(b))
const TIPS = new Set([4, 8, 12, 16, 20])
const UP = new THREE.Vector3(0, 1, 0)

const GREY = new THREE.Color('#9d9da4')
const PALM = new THREE.Color('#7f7f86')
const YELLOW = new THREE.Color('#f2c335')
const NO_GLOW = new THREE.Color(0, 0, 0)

/** Smoothly follow a target set of 21 points; returns the live (smoothed) points. */
function useFollow(pointsRef: RefObject<Vec3[]>, speed: number) {
  const current = useMemo(() => Array.from({ length: 21 }, () => new THREE.Vector3()), [])
  const started = useRef(false)
  const tmp = useMemo(() => new THREE.Vector3(), [])
  const step = (dt: number) => {
    const target = pointsRef.current
    if (!target || target.length < 21) return false
    const k = started.current ? 1 - Math.exp(-dt * speed) : 1
    started.current = true
    for (let i = 0; i < 21; i++) current[i].lerp(tmp.set(target[i][0], target[i][1], target[i][2]), k)
    return true
  }
  return { current, step }
}

/** The patient's hand: solid joints and bones, each finger grey until it is aligned, then yellow. */
function LiveHand({ pointsRef, flagsRef }: { pointsRef: RefObject<Vec3[]>; flagsRef: RefObject<FingerFlag[] | null> }) {
  const joints = useRef<(THREE.Mesh | null)[]>([])
  const bones = useRef<(THREE.Mesh | null)[]>([])
  const { current, step } = useFollow(pointsRef, 15)
  const d = useMemo(() => new THREE.Vector3(), [])
  const materials = useMemo(
    () => Array.from({ length: 6 }, (_, i) =>
      new THREE.MeshStandardMaterial({
        color: (i === 0 ? PALM : GREY).clone(), emissive: NO_GLOW.clone(), emissiveIntensity: 0.35, metalness: 0.5, roughness: 0.4,
      })),
    [],
  )

  useFrame((_, dt) => {
    if (!step(dt)) return
    for (let i = 0; i < 21; i++) joints.current[i]?.position.copy(current[i])
    HAND_EDGES.forEach(([a, b], e) => {
      const bone = bones.current[e]
      if (!bone) return
      d.subVectors(current[b], current[a])
      const len = d.length()
      bone.position.addVectors(current[a], current[b]).multiplyScalar(0.5)
      if (len > 1e-6) bone.quaternion.setFromUnitVectors(UP, d.divideScalar(len))
      bone.scale.set(1, Math.max(len, 1e-3), 1)
    })
    const flags = flagsRef.current
    for (let f = 0; f < 5; f++) {
      const aligned = flags?.[f] === 'ok'
      const m = materials[f + 1]
      m.color.lerp(aligned ? YELLOW : GREY, Math.min(1, dt * 8))
      m.emissive.lerp(aligned ? YELLOW : NO_GLOW, Math.min(1, dt * 8))
    }
  })

  return (
    <group>
      {Array.from({ length: 21 }, (_, i) => (
        <mesh key={`j${i}`} ref={el => { joints.current[i] = el }} material={materials[fingerOf(i) + 1]}>
          <sphereGeometry args={[TIPS.has(i) ? 0.058 : 0.05, 18, 18]} />
        </mesh>
      ))}
      {HAND_EDGES.map((edge, e) => (
        <mesh key={`b${e}`} ref={el => { bones.current[e] = el }} material={materials[edgeFinger(edge) + 1]}>
          <cylinderGeometry args={[0.034, 0.034, 1, 12]} />
        </mesh>
      ))}
    </group>
  )
}

const DOTS_PER_BONE = 6

/** The target pose as a grey dotted outline: rings at the joints and evenly spaced dots along each bone. */
function TargetOutline({ pointsRef }: { pointsRef: RefObject<Vec3[]> }) {
  const dots = useRef<THREE.InstancedMesh>(null)
  const rings = useRef<THREE.InstancedMesh>(null)
  const { current, step } = useFollow(pointsRef, 9)
  const m = useMemo(() => new THREE.Matrix4(), [])
  const p = useMemo(() => new THREE.Vector3(), [])
  const count = HAND_EDGES.length * DOTS_PER_BONE

  useLayoutEffect(() => {
    // start hidden until the first frame places them
    const zero = new THREE.Matrix4().makeScale(0, 0, 0)
    for (let i = 0; i < count; i++) dots.current?.setMatrixAt(i, zero)
    for (let i = 0; i < 21; i++) rings.current?.setMatrixAt(i, zero)
  }, [count])

  useFrame((_, dt) => {
    if (!step(dt) || !dots.current || !rings.current) return
    let k = 0
    for (const [a, b] of HAND_EDGES) {
      for (let s = 1; s <= DOTS_PER_BONE; s++) {
        p.lerpVectors(current[a], current[b], s / (DOTS_PER_BONE + 1))
        dots.current.setMatrixAt(k++, m.makeTranslation(p.x, p.y, p.z))
      }
    }
    for (let i = 0; i < 21; i++) rings.current.setMatrixAt(i, m.makeTranslation(current[i].x, current[i].y, current[i].z))
    dots.current.instanceMatrix.needsUpdate = true
    rings.current.instanceMatrix.needsUpdate = true
  })

  return (
    <group>
      <instancedMesh ref={dots} args={[undefined, undefined, count]} frustumCulled={false}>
        <sphereGeometry args={[0.016, 8, 8]} />
        <meshBasicMaterial color="#d2d2d8" transparent opacity={0.85} depthWrite={false} />
      </instancedMesh>
      <instancedMesh ref={rings} args={[undefined, undefined, 21]} frustumCulled={false}>
        <sphereGeometry args={[0.03, 12, 12]} />
        <meshBasicMaterial color="#e2e2e8" transparent opacity={0.55} depthWrite={false} wireframe />
      </instancedMesh>
    </group>
  )
}

class TwinBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas')
    return Boolean(c.getContext('webgl2') || c.getContext('webgl'))
  } catch {
    return false
  }
}

export default function HandTwin3D({ live, rest, ghost, flags }: {
  /** Live hand in hand space, or null when the camera sees no hand. */
  live: Vec3[] | null
  /** Where the twin settles when there is no hand. */
  rest: Vec3[]
  /** Target pose, already placed over the live hand; null hides it. */
  ghost: Vec3[] | null
  flags: FingerFlag[] | null
}) {
  const liveRef = useRef<Vec3[]>(rest)
  const ghostRef = useRef<Vec3[]>(ghost ?? rest)
  const flagsRef = useRef<FingerFlag[] | null>(flags)
  useEffect(() => {
    liveRef.current = live ?? rest
    if (ghost) ghostRef.current = ghost
    flagsRef.current = live ? flags : null
  }, [live, rest, ghost, flags])
  const webgl = useMemo(() => hasWebGL(), [])

  const fallback = (
    <div className="flex h-full items-center justify-center px-6 text-center text-xs text-foreground/45">
      3D view isn't available on this device. Tracking and coaching still work.
    </div>
  )
  if (!webgl) return fallback

  return (
    <TwinBoundary fallback={fallback}>
      {/* far enough back that a hand held sideways (fingers ~1.3 units from its centre) still fits */}
      <Canvas dpr={[1, 2]} camera={{ position: [0, 0.1, 5.2], fov: 32 }} gl={{ antialias: true, alpha: true }}>
        <ambientLight intensity={0.55} />
        <directionalLight position={[3, 4, 5]} intensity={1.35} />
        <directionalLight position={[-3, -2, 2]} intensity={0.45} />
        {ghost && <TargetOutline pointsRef={ghostRef} />}
        <LiveHand pointsRef={liveRef} flagsRef={flagsRef} />
        <ContactShadows position={[0, -1.35, 0]} opacity={0.35} scale={4} blur={2.4} far={2.5} />
        <OrbitControls enablePan={false} enableZoom={false} minPolarAngle={Math.PI / 4} maxPolarAngle={(3 * Math.PI) / 4}
          autoRotate={!live} autoRotateSpeed={0.7} />
      </Canvas>
    </TwinBoundary>
  )
}
