import type React from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  Brain,
  FileText,
  Gauge,
  Hand,
  LayoutDashboard,
  MessageCircleQuestion,
  ScanLine,
  ShieldCheck,
} from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useReveal } from '../lib/useReveal'

const STEPS = [
  { n: '01', title: 'Scan', body: 'Upload a head CT slice. A calibrated model screens it for hemorrhagic or ischemic stroke and shows where it looked.' },
  { n: '02', title: 'Plan', body: 'A rehab model picks an exercise plan and a difficulty from the scan, the brain region and past sessions, with its reasons.' },
  { n: '03', title: 'Train', body: 'The webcam tracks the hand in real time, scores each pose, and eases off when the face shows strain.' },
  { n: '04', title: 'Track', body: 'Progress, strain and alerts for the patient and the therapist, plus a PDF report and a cited assistant.' },
]

const FEATURES = [
  { icon: ScanLine, title: 'Calibrated CT screening', body: 'EfficientNet at 384 px with a screening threshold fitted on validation. Grad-CAM shows where the evidence came from.' },
  { icon: Hand, title: 'Live hand-pose sessions', body: 'MediaPipe landmarks in the browser. No video leaves the device; only scores are stored.' },
  { icon: Gauge, title: 'Strain-aware difficulty', body: 'Facial effort is estimated each session. At 55% strain the next session gets easier, by rule, not by guess.' },
  { icon: MessageCircleQuestion, title: 'Cited rehab assistant', body: 'Answers only from licence-checked sources, in six languages. Refuses diagnosis and medication questions.' },
  { icon: LayoutDashboard, title: 'Clinic overview', body: 'Every patient on one page, those needing attention first: review flags, high strain, falling scores, inactivity.' },
  { icon: FileText, title: 'Therapist report', body: 'One click for a PDF with the latest scan, the current plan, a progress chart and session history.' },
]

const FIGURES = [
  { value: '97.0%', label: 'stroke slices flagged', note: 'test split, screening rule' },
  { value: '66 / 70', label: 'strokes found', note: 'external test set' },
  { value: '48 / 48', label: 'assistant evaluation', note: 'incl. 8 / 8 safety' },
  { value: '6', label: 'languages', note: 'voice and assistant' },
]

function Wordmark() {
  return (
    <span className="flex items-center gap-2">
      <span className="flex h-6 w-6 items-center justify-center rounded-md border border-white/15 bg-white/[0.04]">
        <Brain className="h-3.5 w-3.5 text-zinc-200" aria-hidden />
      </span>
      <span className="font-display text-[1.35rem] leading-none text-zinc-100">RehabTwin</span>
    </span>
  )
}

export default function Landing() {
  const { user } = useAuth()
  const primary = user ? { to: '/dashboard', label: 'Open dashboard' } : { to: '/login?mode=signup', label: 'Get started' }
  useReveal()

  return (
    <div className="min-h-screen text-zinc-300">
      {/* ── Top bar ───────────────────────────────────────────── */}
      <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-[#09090a]/75 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5">
          <Link to="/" aria-label="RehabTwin home">
            <Wordmark />
          </Link>
          <nav className="hidden items-center gap-7 text-[13px] text-zinc-400 md:flex">
            <a href="#how" className="hover:text-zinc-100">How it works</a>
            <a href="#features" className="hover:text-zinc-100">Product</a>
            <a href="#evidence" className="hover:text-zinc-100">Evidence</a>
            <Link to="/assistant" className="hover:text-zinc-100">Assistant</Link>
          </nav>
          <div className="flex items-center gap-2">
            {!user && (
              <Link to="/login" className="rounded-lg px-3 py-1.5 text-[13px] text-zinc-400 hover:text-zinc-100">
                Log in
              </Link>
            )}
            <Link to={primary.to} className="btn-primary !px-3.5 !py-1.5 !text-[13px]">
              {primary.label}
            </Link>
          </div>
        </div>
      </header>

      {/* ── Hero ──────────────────────────────────────────────── */}
      <section className="relative overflow-hidden">
        <div className="hairline-grid pointer-events-none absolute inset-0" aria-hidden />
        <div className="relative mx-auto max-w-6xl px-5 pb-20 pt-24 md:pt-32">
          <p className="eyebrow reveal flex items-center gap-2">
            <span className="live-dot inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden />
            Post-stroke hand rehabilitation · research prototype
          </p>
          <h1 className="reveal reveal-1 mt-6 max-w-4xl text-[2.9rem] leading-[1.02] sm:text-6xl md:text-[5.2rem]">
            Recovery, measured <span className="italic text-zinc-400">one hand</span> at a time.
          </h1>
          <p className="reveal reveal-2 mt-7 max-w-xl text-[15px] leading-relaxed text-zinc-400 md:text-base">
            RehabTwin reads the brain scan, prescribes hand exercises, coaches every repetition through the webcam, and
            shows the therapist exactly how recovery is going. Built on neuroplasticity: the brain rewires with focused,
            repeated practice.
          </p>
          <div className="reveal reveal-3 mt-9 flex flex-wrap items-center gap-3">
            <Link to={user ? '/scan' : '/login?mode=signup&next=%2Fscan'} className="btn-primary">
              Start with a scan <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
            <Link to="/assistant" className="btn-ghost">
              Ask the assistant
            </Link>
          </div>

          {/* product panel */}
          <div data-reveal className="mt-20 overflow-hidden rounded-2xl border border-white/[0.08] bg-gradient-to-b from-white/[0.05] to-white/[0.01] shadow-[0_40px_120px_-40px_rgba(0,0,0,0.9)]">
            <div className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-2.5">
              <span className="h-2.5 w-2.5 rounded-full bg-white/10" />
              <span className="h-2.5 w-2.5 rounded-full bg-white/10" />
              <span className="h-2.5 w-2.5 rounded-full bg-white/10" />
              <span className="eyebrow ml-3 !text-[10px]">rehabtwin · session 12</span>
            </div>
            <div className="grid gap-px bg-white/[0.06] md:grid-cols-3">
              <div className="bg-[#0d0d0f] p-6">
                <p className="eyebrow">Latest scan</p>
                <p className="font-display mt-3 text-3xl text-zinc-100">Ischemic stroke</p>
                <p className="mt-2 text-sm text-zinc-500">Chance of stroke 91% · left motor region</p>
                <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
                  <div className="h-full w-[91%] rounded-full bg-zinc-200" />
                </div>
              </div>
              <div className="bg-[#0d0d0f] p-6">
                <p className="eyebrow">Hand-pose match</p>
                <p className="font-display mt-3 text-3xl text-zinc-100">56%</p>
                <p className="mt-2 text-sm text-zinc-500">Up from 38% over four sessions</p>
                <svg viewBox="0 0 200 48" className="mt-4 h-12 w-full" aria-hidden>
                  <polyline points="0,40 50,32 100,28 150,22 200,10" fill="none" stroke="#e4e4e7" strokeWidth="1.5" />
                  {[[0, 40], [50, 32], [100, 28], [150, 22], [200, 10]].map(([x, y]) => (
                    <circle key={x} cx={x} cy={y} r="2.5" fill="#09090a" stroke="#e4e4e7" strokeWidth="1.5" />
                  ))}
                </svg>
              </div>
              <div className="bg-[#0d0d0f] p-6">
                <p className="eyebrow">Next session</p>
                <p className="font-display mt-3 text-3xl text-zinc-100">Medium</p>
                <p className="mt-2 text-sm text-zinc-500">Strain fell to 27%, so difficulty steps up.</p>
                <p className="font-annotate mt-4 text-xl text-zinc-400">fine motor &amp; extension →</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── How it works ──────────────────────────────────────── */}
      <section id="how" className="border-t border-white/[0.06]">
        <div className="mx-auto max-w-6xl px-5 py-24">
          <p data-reveal className="eyebrow">How it works</p>
          <h2 data-reveal style={{ '--d': '60ms' } as React.CSSProperties} className="mt-4 max-w-2xl text-4xl leading-tight md:text-5xl">
            From one scan to a daily routine, <span className="italic text-zinc-400">without guesswork.</span>
          </h2>
          <div className="mt-14 grid gap-px overflow-hidden rounded-2xl border border-white/[0.08] bg-white/[0.06] md:grid-cols-4">
            {STEPS.map((s, i) => (
              <div key={s.n} data-reveal style={{ '--d': `${i * 70}ms` } as React.CSSProperties} className="bg-[#0c0c0e] p-6">
                <p className="font-mono text-xs text-zinc-500">{s.n}</p>
                <h3 className="mt-6 text-lg font-medium text-zinc-100">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{s.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Features ──────────────────────────────────────────── */}
      <section id="features" className="border-t border-white/[0.06]">
        <div className="mx-auto max-w-6xl px-5 py-24">
          <p data-reveal className="eyebrow">Product</p>
          <h2 data-reveal style={{ '--d': '60ms' } as React.CSSProperties} className="mt-4 max-w-2xl text-4xl leading-tight md:text-5xl">
            Everything a therapist needs, <span className="italic text-zinc-400">nothing they don&apos;t.</span>
          </h2>
          <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, body }, i) => (
              <div key={title} data-reveal style={{ '--d': `${(i % 3) * 70}ms` } as React.CSSProperties} className="card card-hover rounded-2xl p-6">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-white/[0.03]">
                  <Icon className="h-4 w-4 text-zinc-200" aria-hidden />
                </span>
                <h3 className="mt-5 text-[15px] font-medium text-zinc-100">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Evidence ──────────────────────────────────────────── */}
      <section id="evidence" className="border-t border-white/[0.06]">
        <div className="mx-auto max-w-6xl px-5 py-24">
          <div className="grid gap-12 md:grid-cols-[1fr_1.3fr]">
            <div>
              <p data-reveal className="eyebrow">Evidence</p>
              <h2 data-reveal style={{ '--d': '60ms' } as React.CSSProperties} className="mt-4 text-4xl leading-tight md:text-5xl">
                Numbers we can <span className="italic text-zinc-400">stand behind.</span>
              </h2>
              <p data-reveal style={{ '--d': '120ms' } as React.CSSProperties} className="mt-5 max-w-md text-sm leading-relaxed text-zinc-400">
                Every figure comes from a held-out evaluation, run once, and is documented with its limits in the model
                cards. Missing a stroke is the costliest error, so the screening rule trades false alarms for fewer misses.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/[0.08] bg-white/[0.06]">
              {FIGURES.map((f, i) => (
                <div key={f.label} data-reveal style={{ '--d': `${i * 70}ms` } as React.CSSProperties} className="bg-[#0c0c0e] p-6">
                  <p className="font-display text-4xl text-zinc-100 md:text-5xl">{f.value}</p>
                  <p className="mt-2 text-sm text-zinc-300">{f.label}</p>
                  <p className="eyebrow mt-1 !text-[10px]">{f.note}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ── CTA ───────────────────────────────────────────────── */}
      <section className="border-t border-white/[0.06]">
        <div className="mx-auto max-w-6xl px-5 py-24 text-center">
          <h2 data-reveal className="mx-auto max-w-3xl text-4xl leading-tight md:text-6xl">
            The brain rewires with practice. <span className="italic text-zinc-400">We make practice count.</span>
          </h2>
          <div data-reveal style={{ '--d': '100ms' } as React.CSSProperties} className="mt-10 flex flex-wrap justify-center gap-3">
            <Link to={primary.to} className="btn-primary">
              {primary.label} <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
            <a href="#how" className="btn-ghost">See how it works</a>
          </div>
        </div>
      </section>

      {/* ── Footer ────────────────────────────────────────────── */}
      <footer className="border-t border-white/[0.06]">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-10 md:flex-row md:items-center md:justify-between">
          <div className="space-y-2">
            <Wordmark />
            <p className="flex items-center gap-1.5 text-xs text-zinc-500">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden /> Research prototype. Not a medical device and not a
              diagnosis. In an emergency, call your local emergency number.
            </p>
          </div>
          <div className="flex gap-5 text-xs text-zinc-500">
            <Link to="/assistant" className="hover:text-zinc-200">Assistant</Link>
            <Link to="/dashboard" className="hover:text-zinc-200">Dashboard</Link>
            <a href="https://github.com/ishaansatapathy/NeuroSense_HydraDb" target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 hover:text-zinc-200">
              Source <ArrowUpRight className="h-3 w-3" aria-hidden />
            </a>
          </div>
        </div>
      </footer>
    </div>
  )
}
