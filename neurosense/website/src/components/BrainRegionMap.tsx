import { useId } from 'react'
import { REGION_COLORS, type AffectedZone, type BrainRegion, type LesionSide } from '../lib/brainRules'

const LEFT_HEMI = 'M146 22 C 62 22, 22 92, 22 176 C 22 262, 70 322, 146 322 Z'
const RIGHT_HEMI = 'M154 22 C 238 22, 278 92, 278 176 C 278 262, 230 322, 154 322 Z'

const REGION_LABEL: Record<BrainRegion, string> = {
  frontal: 'Frontal',
  parietal: 'Parietal',
  temporal: 'Temporal',
  occipital: 'Occipital',
  deep: 'Deep / Basal ganglia',
  lateral: 'MCA territory',
  brainstem: 'Brainstem',
}

/** Shapes drawn inside one hemisphere; `outer` is the x of the hemisphere's lateral edge. */
function regionShape(region: BrainRegion, side: 'left' | 'right') {
  const outer = side === 'left' ? 22 : 278
  const toward = (d: number) => (side === 'left' ? outer + d : outer - d)
  const mid = side === 'left' ? 146 : 154
  switch (region) {
    case 'frontal':
      return <rect x={Math.min(outer, mid)} y={20} width={124} height={108} />
    case 'parietal':
      return <rect x={Math.min(outer, mid)} y={128} width={124} height={92} />
    case 'occipital':
      return <rect x={Math.min(outer, mid)} y={220} width={124} height={104} />
    case 'temporal':
      return <rect x={Math.min(outer, toward(46))} y={140} width={46} height={96} />
    case 'lateral':
      return <rect x={Math.min(outer, toward(62))} y={92} width={62} height={120} />
    case 'deep':
      return <ellipse cx={side === 'left' ? 118 : 182} cy={172} rx={22} ry={32} />
    case 'brainstem':
      return <circle cx={side === 'left' ? 140 : 160} cy={196} r={12} />
  }
}

export default function BrainRegionMap({
  lesionSide,
  affectedZones,
  compact = false,
}: {
  lesionSide: LesionSide
  affectedZones: AffectedZone[]
  compact?: boolean
}) {
  const uid = useId().replace(/:/g, '')
  const side: 'left' | 'right' = lesionSide ?? 'left'
  const clipId = `${uid}-${side}`
  const regions = [
    ...new Map(affectedZones.filter((z) => z.region in REGION_LABEL).map((z) => [z.region, z])).values(),
  ]

  return (
    <div className="w-full flex flex-col items-center gap-3">
      <svg
        viewBox="0 0 300 344"
        className={compact ? 'w-full max-w-[220px]' : 'w-full max-w-[340px]'}
        role="img"
        aria-label={`Top-down brain map, affected regions on the ${side} hemisphere`}
      >
        <defs>
          <clipPath id={clipId}>
            <path d={side === 'left' ? LEFT_HEMI : RIGHT_HEMI} />
          </clipPath>
        </defs>

        <path d={LEFT_HEMI} fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.18)" strokeWidth={1.5} />
        <path d={RIGHT_HEMI} fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.18)" strokeWidth={1.5} />

        {[128, 220].map((y) => (
          <line key={y} x1={26} x2={274} y1={y} y2={y} stroke="rgba(255,255,255,0.07)" strokeDasharray="4 5" />
        ))}

        <g clipPath={`url(#${clipId})`}>
          {regions.map((z) => (
            <g
              key={z.region}
              fill={REGION_COLORS[z.region]}
              fillOpacity={0.2 + z.severity * 0.55}
              stroke={REGION_COLORS[z.region]}
              strokeOpacity={0.9}
              strokeWidth={1.5}
            >
              {regionShape(z.region, side)}
            </g>
          ))}
        </g>

        <text x={84} y={14} textAnchor="middle" fontSize={11} fill="rgba(255,255,255,0.45)">L</text>
        <text x={216} y={14} textAnchor="middle" fontSize={11} fill="rgba(255,255,255,0.45)">R</text>
        <text x={150} y={340} textAnchor="middle" fontSize={9} fill="rgba(255,255,255,0.3)">back of head</text>
      </svg>

      {!compact && regions.length > 0 && (
        <div className="flex flex-wrap justify-center gap-x-4 gap-y-1.5">
          {regions.map((z) => (
            <span key={z.region} className="flex items-center gap-1.5 text-xs text-foreground/60">
              <span className="w-2.5 h-2.5 rounded-sm" style={{ background: REGION_COLORS[z.region] }} />
              {REGION_LABEL[z.region]} · {Math.round(z.severity * 100)}%
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
