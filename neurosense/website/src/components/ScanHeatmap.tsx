import { useEffect, useState } from 'react'
import { Loader2, ScanSearch } from 'lucide-react'
import { getScanHeatmap } from '../lib/api'

type State = { status: 'loading' } | { status: 'ready'; url: string } | { status: 'none' }

/** Grad-CAM overlay for a stroke result: which parts of the slice raised the model's score for its label. */
export default function ScanHeatmap({ scanId }: { scanId: string }) {
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    let live = true
    let url: string | null = null
    void getScanHeatmap(scanId)
      .catch(() => null)
      .then((u) => {
        url = u
        if (!live) {
          if (u) URL.revokeObjectURL(u)
          return
        }
        setState(u ? { status: 'ready', url: u } : { status: 'none' })
      })
    return () => {
      live = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [scanId])

  if (state.status === 'none') return null

  return (
    <figure className="rounded-xl border border-violet-500/20 bg-violet-500/5 p-4">
      <figcaption className="mb-3 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-wider text-violet-300/90">
        <ScanSearch className="h-3.5 w-3.5" aria-hidden /> Where the model looked
      </figcaption>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
        <div className="flex aspect-square w-full max-w-64 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-black">
          {state.status === 'loading' ? (
            <Loader2 className="h-6 w-6 animate-spin text-foreground/40" aria-label="Loading heatmap" />
          ) : (
            <img src={state.url} alt="Scan with a heatmap of the regions behind the model's result" className="h-full w-full object-contain" />
          )}
        </div>
        <div className="space-y-2 text-xs leading-relaxed text-foreground/60">
          <p>
            Red and yellow areas raised the model&apos;s score for this result the most; uncoloured areas had little
            effect.
          </p>
          <p>
            This explains the model, not the patient. It is not an outline of the lesion: it is coarse, and it can point
            at the skull or artefacts if the model relies on them. A clinician must read the scan itself.
          </p>
          <p className="text-foreground/40">Method: Grad-CAM on the last convolutional layer.</p>
        </div>
      </div>
    </figure>
  )
}
