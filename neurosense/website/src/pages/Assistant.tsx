import { useEffect, useRef, useState, type FormEvent } from 'react'
import { BookOpen, Loader2, MessageCircleQuestion, PhoneCall, Send, ShieldAlert, UserRound } from 'lucide-react'
import { askAssistant, type AssistantReply } from '../lib/api'
import { useI18n } from '../lib/i18n'

interface Turn {
  id: number
  question: string
  reply?: AssistantReply
  error?: string
}

const SUGGESTIONS = [
  'What is constraint-induced movement therapy?',
  'How does exercise help the brain recover after a stroke?',
  'How am I doing in my sessions?',
  'What is mirror therapy?',
]

/** Citation markers like [2] become superscript links to the source list; [patient] becomes a small tag. */
function AnswerText({ text, turnId }: { text: string; turnId: number }) {
  const parts = text.split(/(\[\d+\]|\[patient\])/g)
  return (
    <p className="whitespace-pre-line leading-relaxed text-foreground/90">
      {parts.map((part, i) => {
        const n = part.match(/^\[(\d+)\]$/)
        if (n) {
          return (
            <a key={i} href={`#src-${turnId}-${n[1]}`} className="mx-0.5 align-super text-[10px] font-semibold text-violet-300 hover:underline">
              {n[1]}
            </a>
          )
        }
        if (part === '[patient]') {
          return (
            <span key={i} className="mx-0.5 rounded bg-white/10 px-1 align-super text-[10px] text-foreground/60" title="From your own session data">
              your data
            </span>
          )
        }
        return <span key={i}>{part}</span>
      })}
    </p>
  )
}

function ReplyCard({ turn }: { turn: Turn }) {
  const r = turn.reply
  if (turn.error) {
    return <p role="alert" className="rounded-xl border border-red-500/25 bg-red-500/10 px-4 py-3 text-sm text-red-200">{turn.error}</p>
  }
  if (!r) {
    return (
      <div className="flex items-center gap-2 px-1 text-sm text-foreground/50" role="status">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Looking through the sources…
      </div>
    )
  }
  if (r.category === 'emergency') {
    return (
      <div role="alert" className="flex gap-3 rounded-xl border border-red-500/40 bg-red-500/15 px-4 py-3 text-sm text-red-100">
        <PhoneCall className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
        <p className="font-medium leading-relaxed">{r.answer}</p>
      </div>
    )
  }
  const refused = r.category !== 'answer'
  return (
    <div className={`space-y-3 rounded-xl border px-4 py-3 text-sm ${refused ? 'border-amber-500/25 bg-amber-500/5' : 'border-white/10 bg-white/[0.03]'}`}>
      {refused ? (
        <p className="flex gap-2 leading-relaxed text-foreground/80">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300/80" aria-hidden /> {r.answer}
        </p>
      ) : (
        <AnswerText text={r.answer} turnId={turn.id} />
      )}
      {r.sources.length > 0 && (
        <div className="border-t border-white/5 pt-2">
          <p className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-foreground/40">
            <BookOpen className="h-3.5 w-3.5" aria-hidden /> Sources
          </p>
          <ol className="space-y-1">
            {r.sources.map((s) => (
              <li key={s.n} id={`src-${turn.id}-${s.n}`} className="text-xs text-foreground/60">
                <span className="mr-1 font-semibold text-violet-300">{s.n}.</span>
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noreferrer noopener" className="text-foreground/80 underline-offset-2 hover:underline">
                    {s.title}
                  </a>
                ) : (
                  <span className="text-foreground/80">{s.title}</span>
                )}
                {s.section && <span className="text-foreground/40"> · {s.section}</span>}
                {s.attribution && <span className="block pl-4 text-[10px] text-foreground/35">{s.attribution}</span>}
              </li>
            ))}
          </ol>
        </div>
      )}
      {r.used_patient_data && (
        <p className="flex items-center gap-1.5 text-[11px] text-foreground/45">
          <UserRound className="h-3.5 w-3.5" aria-hidden /> Used your session results.
        </p>
      )}
      <p className="text-[11px] text-foreground/35">{r.disclaimer}</p>
    </div>
  )
}

export default function Assistant() {
  const { lang } = useI18n()
  const [turns, setTurns] = useState<Turn[]>([])
  const [question, setQuestion] = useState('')
  const busy = turns.some((t) => !t.reply && !t.error)
  const bottom = useRef<HTMLDivElement>(null)
  const nextId = useRef(1)

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns])

  const ask = async (q: string) => {
    const text = q.trim()
    if (!text || busy) return
    const id = nextId.current++
    // the last two answered exchanges give follow-up questions their context
    const history = turns
      .filter((t) => t.reply?.category === 'answer')
      .slice(-2)
      .map((t) => ({ q: t.question, a: t.reply!.answer }))
    setTurns((ts) => [...ts, { id, question: text }])
    setQuestion('')
    try {
      const reply = await askAssistant(text, lang, history)
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, reply } : t)))
    } catch (err) {
      const error = err instanceof Error ? err.message : 'The assistant could not answer.'
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, error } : t)))
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void ask(question)
  }

  return (
    <main className="mx-auto flex min-h-[calc(100vh-80px)] max-w-3xl flex-col px-4 py-8 md:px-6">
      <header className="mb-6">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <MessageCircleQuestion className="h-6 w-6 text-violet-300" aria-hidden /> Rehab assistant
        </h1>
        <p className="mt-1 text-sm text-foreground/55">
          Answers come only from licence-checked rehabilitation sources and your own session results, with citations.
          It cannot diagnose or advise on medicines. In an emergency, call your local emergency number.
        </p>
      </header>

      <section className="flex-1 space-y-5" aria-live="polite">
        {turns.length === 0 && (
          <div className="grid gap-2 sm:grid-cols-2">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => void ask(s)}
                className="rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-left text-sm text-foreground/75 hover:bg-white/[0.06]"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        {turns.map((t) => (
          <div key={t.id} className="space-y-2">
            <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-violet-600/25 px-4 py-2 text-sm text-foreground/90">
              {t.question}
            </p>
            <ReplyCard turn={t} />
          </div>
        ))}
        <div ref={bottom} />
      </section>

      <form onSubmit={submit} className="sticky bottom-4 mt-6 flex gap-2 rounded-2xl border border-white/10 bg-neutral-900/90 p-2 backdrop-blur">
        <label htmlFor="assistant-q" className="sr-only">Your question</label>
        <textarea
          id="assistant-q"
          rows={1}
          value={question}
          maxLength={1000}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              void ask(question)
            }
          }}
          placeholder="Ask about your rehab, exercises or progress…"
          className="max-h-40 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-foreground/35"
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="btn-primary flex items-center gap-1.5 rounded-xl px-4 text-sm disabled:opacity-40"
          aria-label="Send"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Send className="h-4 w-4" aria-hidden />}
        </button>
      </form>
    </main>
  )
}
