/**
 * Says plainly what a scan figure is, wherever one is shown, so nobody reads a heuristic as a measurement:
 *  - region: the typical brain region for the predicted stroke type (ml/brain_region_rules.py), not found on the image;
 *  - zones: zone severities, lesion coverage and asymmetry from image brightness and left-right differences
 *    (brain_scan_analyzer.py), not a segmented lesion.
 */
import { Info } from 'lucide-react'

const TEXT = {
  region: 'Typical region for this stroke type. It is not located on this scan.',
  zones:
    'Experimental estimate from image brightness and left-right asymmetry, not a measured lesion. Not for clinical decisions.',
}

export default function EstimateNote({ kind, className = '' }: { kind: keyof typeof TEXT; className?: string }) {
  return (
    <p className={`flex items-start gap-1.5 text-[11px] leading-snug text-amber-200/75 ${className}`}>
      <Info className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden />
      <span>{TEXT[kind]}</span>
    </p>
  )
}
