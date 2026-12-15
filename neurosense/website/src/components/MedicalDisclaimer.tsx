import { Info } from 'lucide-react'

export default function MedicalDisclaimer({ className = '' }: { className?: string }) {
  return (
    <div
      role="note"
      className={`flex items-start gap-2.5 rounded-xl border border-amber-500/20 bg-amber-500/5 px-4 py-3 text-xs leading-relaxed text-amber-100/70 ${className}`}
    >
      <Info className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" aria-hidden />
      <p>
        <span className="font-semibold text-amber-200">Not a medical diagnosis.</span> RehabTwin is a
        rehabilitation exercise guide and a research prototype. Scan results and exercise plans are not a
        substitute for a doctor or physiotherapist. Check with your care team before starting or changing
        any exercise.
      </p>
    </div>
  )
}
