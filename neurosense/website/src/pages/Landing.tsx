import type React from 'react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Lenis from 'lenis'
import { useAuth } from '../lib/auth'
import { armSession } from '../lib/sessionGate'
import { LANGUAGES, useI18n, type Lang } from '../lib/i18n'
import './landing.css'

/** Landing copy. English and Hindi here; every language in the picker also drives the voice coach and pose prompts. */
const COPY = {
  en: {
    start: 'Start the app',
    starting: 'Starting…',
    h1: 'Hand and arm practice after a stroke, at home.',
    lede: 'One button starts a session. The webcam watches each pose, a voice guides you in your language, and the poses get harder as your hand gets better.',
    s1: 'Practise at home with', hl1: 'your webcam as the coach', s2: ',', hl2: 'a voice in your language', s3: 'and', hl3: 'a plan your therapist can check', s4: '.',
    again: 'No login and no scan needed to begin. A therapist can add reports and a scan later.',
    foot: 'A practice aid, not a medical device and not a diagnosis. If stroke signs come back suddenly, call 108.',
  },
  hi: {
    start: 'ऐप शुरू करें',
    starting: 'शुरू हो रहा है…',
    h1: 'स्ट्रोक के बाद हाथ और बाँह का अभ्यास, घर पर।',
    lede: 'एक बटन से सत्र शुरू होता है। वेबकैम हर पोज़ देखता है, आपकी भाषा में आवाज़ आपको बताती है, और हाथ बेहतर होने पर पोज़ कठिन होते जाते हैं।',
    s1: 'घर पर अभ्यास करें,', hl1: 'वेबकैम आपका कोच', s2: ',', hl2: 'आपकी भाषा में आवाज़', s3: 'और', hl3: 'थेरेपिस्ट जाँच सके ऐसी योजना', s4: '।',
    again: 'शुरू करने के लिए लॉगिन या स्कैन की ज़रूरत नहीं। थेरेपिस्ट बाद में रिपोर्ट और स्कैन जोड़ सकते हैं।',
    foot: 'यह अभ्यास में मदद है, कोई मेडिकल उपकरण या निदान नहीं। स्ट्रोक के लक्षण अचानक लौटें तो 108 पर कॉल करें।',
  },
}

const COLS: Record<'en' | 'hi', [string, string][]> = {
  en: [
    ['Hand training', '25 hand poses, from a relaxed spread to single-finger work. The webcam checks each pose and counts it when you hold it.'],
    ['Arm and shoulder', 'Arm raise, elbow bend, arm out to the side and wrist circles, tracked from the same camera.'],
    ['Levels up by itself', 'A pose you do cleanly in two sessions in a row is swapped for the next harder one. When your face shows strain, the next session gets easier.'],
    ['Plan with its reasons', 'From the reports, each exercise shows the line in the report and the study behind it, ready for the therapist.'],
  ],
  hi: [
    ['हाथ का अभ्यास', '25 हाथ के पोज़, ढीली खुली हथेली से लेकर एक-एक उँगली तक। वेबकैम हर पोज़ जाँचता है और पकड़े रखने पर गिनता है।'],
    ['बाँह और कंधा', 'बाँह ऊपर, कोहनी मोड़ना, बाँह बगल में और कलाई घुमाना, उसी कैमरे से।'],
    ['अपने आप लेवल अप', 'जो पोज़ आप लगातार दो सत्रों में ठीक से करें, उसकी जगह अगला कठिन पोज़ आता है। चेहरे पर तनाव दिखे तो अगला सत्र आसान होता है।'],
    ['कारण के साथ योजना', 'रिपोर्ट से बनी योजना में हर व्यायाम के साथ रिपोर्ट की लाइन और उसका अध्ययन दिखता है।'],
  ],
}

function Hand() {
  const pts = [[60, 128], [40, 104], [30, 84], [24, 66], [20, 50], [52, 90], [50, 62], [49, 42], [48, 26], [64, 88], [66, 58], [67, 36], [68, 18], [74, 92], [80, 66], [84, 48], [87, 34], [82, 100], [92, 82], [98, 70], [103, 60]]
  return (
    <svg viewBox="0 0 120 140" className="ns-hand">
      <path d="M60 128 L40 104 L30 84 L24 66 L20 50 M60 128 L52 90 L50 62 L49 42 L48 26 M60 128 L64 88 L66 58 L67 36 L68 18 M60 128 L74 92 L80 66 L84 48 L87 34 M60 128 L82 100 L92 82 L98 70 L103 60" />
      {pts.map(([x, y], i) => <circle key={i} cx={x} cy={y} r={i ? 2.4 : 3} />)}
    </svg>
  )
}

export default function Landing() {
  const { user, loginAsGuest } = useAuth()
  const { lang, setLang } = useI18n()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const root = useRef<HTMLDivElement>(null)
  const c = lang === 'hi' ? COPY.hi : COPY.en
  const cols = lang === 'hi' ? COLS.hi : COLS.en

  // Lenis smooth scroll, a small drift on the frames, and reveals as sections arrive. None of it with reduced motion.
  useEffect(() => {
    const el = root.current
    if (!el) return
    const seen = new IntersectionObserver(
      (es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('ns-in'); seen.unobserve(e.target) } }),
      { rootMargin: '0px 0px -12% 0px' },
    )
    el.querySelectorAll('[data-ns-reveal]').forEach((n) => seen.observe(n))
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return () => seen.disconnect()
    const lenis = new Lenis({ lerp: 0.11, wheelMultiplier: 0.9 })
    let id = 0
    const raf = (t: number) => { lenis.raf(t); id = requestAnimationFrame(raf) }
    id = requestAnimationFrame(raf)
    const frames = [...el.querySelectorAll<HTMLElement>('.ns-frame[data-speed]')]
    const wide = matchMedia('(min-width: 861px)')
    lenis.on('scroll', ({ scroll }: { scroll: number }) => {
      if (!wide.matches || scroll > innerHeight * 1.2) return
      for (const f of frames) f.style.transform = `translate3d(0, ${(-scroll * Number(f.dataset.speed)).toFixed(1)}px, 0)`
    })
    return () => { cancelAnimationFrame(id); lenis.destroy(); seen.disconnect() }
  }, [])

  // One click: a guest session if nobody is signed in, then straight into the exercises.
  const start = async () => {
    setBusy(true); setErr('')
    try {
      if (!user) await loginAsGuest()
      armSession()
      navigate('/session')
    } catch {
      setErr(lang === 'hi' ? 'सर्वर से जुड़ नहीं पाए। थोड़ी देर में फिर कोशिश करें।' : 'Could not reach the server. Try again in a moment.')
      setBusy(false)
    }
  }
  const Start = ({ small }: { small?: boolean }) => (
    <button type="button" className={`ns-start${small ? ' small' : ''}`} onClick={() => void start()} disabled={busy}>
      {busy ? c.starting : c.start} <span aria-hidden>+</span>
    </button>
  )

  return (
    <div className="ns" ref={root} lang={lang}>
      <header className="ns-bar">
        <span className="ns-brand">NeuroSense</span>
        <div className="ns-cells">
          <label className="ns-lang">
            <span className="sr-only">Language</span>
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
            </select>
          </label>
          <span className="ns-hide-sm" style={{ padding: 0, border: 0 }}><Start small /></span>
        </div>
      </header>

      <section className="ns-hero">
        <div className="ns-frames" aria-hidden>
          <figure className="ns-frame ns-f4" data-speed="-0.12" style={{ '--d': 0 } as React.CSSProperties}>
            <p className="ns-study">GRASP programme, Harris et al., <i>Stroke</i> 2009</p>
            <p>Randomised trial, 103 people. A graded arm programme added to inpatient care improved arm function.</p>
            <figcaption className="ns-tag">Evidence</figcaption>
          </figure>
          <figure className="ns-frame ns-f1" data-speed="0.10" style={{ '--d': 1 } as React.CSSProperties}>
            <blockquote>“Restricted diffusion in the right fronto-parietal region and right internal capsule.”</blockquote>
            <figcaption className="ns-tag">MRI brain report, day 0</figcaption>
          </figure>
          <figure className="ns-frame ns-f2 ns-scan" data-speed="-0.06" style={{ '--d': 2 } as React.CSSProperties}>
            <Hand />
            <figcaption className="ns-tag">Hand pose, webcam</figcaption>
          </figure>
          <figure className="ns-frame ns-f6" data-speed="-0.09" style={{ '--d': 3 } as React.CSSProperties}>
            <svg viewBox="0 0 220 96" className="ns-graph">
              <path d="M30 48 H80 M110 48 H160 M175 40 L200 18 M175 56 L200 78" />
              <rect x="6" y="36" width="48" height="24" /><rect x="80" y="36" width="30" height="24" /><rect x="160" y="36" width="24" height="24" />
              <circle cx="204" cy="14" r="9" /><circle cx="204" cy="82" r="9" />
            </svg>
            <figcaption className="ns-tag">Patient graph in HydraDB</figcaption>
          </figure>
          <figure className="ns-frame ns-f5" data-speed="0.08" style={{ '--d': 4 } as React.CSSProperties}>
            <p><span className="ns-dot" />Fall risk. Seated exercises only.</p>
            <figcaption className="ns-tag">Safety rule</figcaption>
          </figure>
          <figure className="ns-frame ns-f3" data-speed="0.16" style={{ '--d': 5 } as React.CSSProperties}>
            <b className="ns-num">0.62</b><span className="ns-meter"><i /></span>
            <p>Hand opening, weaker side against the stronger side. 1.0 is equal.</p>
            <figcaption className="ns-tag">Example measurement</figcaption>
          </figure>
        </div>
        <div className="ns-hero-text">
          <h1>{c.h1}</h1>
          <p className="ns-lede">{c.lede}</p>
          <Start />
          {err && <p className="ns-err" role="alert">{err}</p>}
        </div>
      </section>

      <section className="ns-how">
        <p className="ns-statement" data-ns-reveal>
          {c.s1} <mark className="ns-hl lilac">{c.hl1}</mark>{c.s2} <mark className="ns-hl sand">{c.hl2}</mark> {c.s3}{' '}
          <mark className="ns-hl paper">{c.hl3}</mark>{c.s4}
        </p>
        <div className="ns-cols">
          {cols.map(([h, p], i) => (
            <div key={h} data-ns-reveal style={{ '--d': i } as React.CSSProperties}><h3>{h}</h3><p>{p}</p></div>
          ))}
        </div>
        <div className="ns-again"><Start /><p>{c.again}</p></div>
      </section>

      <footer className="ns-foot">
        <p>{c.foot}</p>
        <p className="ns-mark" aria-hidden>NeuroSense</p>
      </footer>
    </div>
  )
}
