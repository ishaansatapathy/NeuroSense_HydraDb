/** Per-finger readout beside the 3D twin: live bend as a bar, the target as a tick, aligned fingers in yellow. */
import { FINGERS, type Bend } from '../lib/handModel'
import { fingerName } from '../lib/coachText'
import type { Lang } from '../lib/i18n'
import type { FingerFlag } from './HandTwin3D'

export default function TwinReadout({ live, target, flags, lang, level, passBar, source }: {
  live: Bend | null
  target: Bend | null
  flags: FingerFlag[] | null
  lang: Lang
  level: 0 | 1 | 2
  passBar: number
  source: 'camera' | 'glove'
}) {
  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex items-center justify-between gap-2 text-[10px] uppercase tracking-wider text-foreground/45">
        <span>Finger bend</span>
        <span className="rounded-full border border-white/10 px-2 py-0.5 normal-case tracking-normal text-foreground/60">
          source: {source}
        </span>
      </div>
      <ul className="flex flex-col gap-2.5">
        {FINGERS.map((f, i) => {
          const aligned = flags?.[i] === 'ok'
          const pct = live ? Math.round(live[i] * 100) : null
          return (
            <li key={f} className="grid grid-cols-[7.5rem_1fr_2.5rem] items-center gap-2 text-xs">
              {/* wide enough for the longer names in Tamil, Malayalam or Urdu; the title holds the full name anyway */}
              <span title={fingerName(lang, f)} className={`truncate ${aligned ? 'text-yellow-300' : 'text-foreground/70'}`}>
                {fingerName(lang, f)}
              </span>
              <span className="relative h-2 rounded-full bg-white/[0.06]">
                {pct !== null && (
                  <span
                    className={`absolute inset-y-0 left-0 rounded-full transition-[width] duration-150 ${aligned ? 'bg-yellow-400/85' : 'bg-zinc-400/60'}`}
                    style={{ width: `${pct}%` }}
                  />
                )}
                {target && (
                  <span
                    className="absolute -top-1 h-4 w-0.5 rounded bg-foreground/70"
                    style={{ left: `calc(${Math.round(target[i] * 100)}% - 1px)` }}
                    title="target"
                  />
                )}
              </span>
              <span className="text-right tabular-nums text-foreground/50">{pct === null ? '—' : `${pct}%`}</span>
            </li>
          )
        })}
      </ul>
      <div className="mt-auto flex flex-wrap items-center gap-2 text-[11px] text-foreground/55">
        <span className="rounded-md border border-white/10 px-2 py-1">
          pass bar <b className="tabular-nums text-foreground/80">{passBar}%</b>
        </span>
        {level > 0 && (
          <span className="rounded-md border border-amber-400/30 bg-amber-400/10 px-2 py-1 text-amber-200">
            assist level {level} — partial bend counts
          </span>
        )}
      </div>
      <p className="text-[10px] leading-snug text-foreground/35">Bar = your bend now · tick = what this pose asks for · yellow = aligned</p>
    </div>
  )
}
