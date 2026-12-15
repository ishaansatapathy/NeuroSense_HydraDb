import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { CircleUserRound, KeyRound, LogOut, ShieldCheck } from 'lucide-react'
import { changePassword } from '../lib/api'
import { ROLE_LABEL, useAuth } from '../lib/auth'

export default function UserMenu() {
  const { user, logout, refresh } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [changing, setChanging] = useState(false)
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!user) return null
  const isGuest = user.id === 'guest'

  const signOut = async () => {
    setOpen(false)
    await logout()
    navigate('/login', { replace: true })
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await changePassword(current, next)
      // The server ends every session after a password change, this one included.
      await refresh()
      navigate('/login', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change the password.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => {
          setOpen((o) => !o)
          setChanging(false)
          setError('')
        }}
        aria-expanded={open}
        aria-haspopup="menu"
        className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2 py-1.5 text-sm text-foreground/70 hover:text-foreground"
      >
        <CircleUserRound className="h-4 w-4" aria-hidden />
        <span className="hidden max-w-28 truncate sm:inline">{user.display_name || user.email}</span>
      </button>
      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-72 rounded-xl border border-white/10 bg-neutral-900 p-3 shadow-xl" role="menu">
          <div className="border-b border-white/10 pb-2.5">
            <p className="truncate text-sm font-medium">{user.display_name || user.email}</p>
            <p className="truncate text-xs text-foreground/50">{user.email}</p>
            <span className="mt-1.5 inline-block rounded-full border border-violet-400/25 bg-violet-500/10 px-2 py-0.5 text-[11px] text-violet-200">
              {ROLE_LABEL[user.role]}
            </span>
          </div>

          {changing ? (
            <form onSubmit={submit} className="space-y-2 pt-3">
              <input
                type="password"
                autoComplete="current-password"
                placeholder="Current password"
                required
                value={current}
                onChange={(e) => setCurrent(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-sm outline-none focus:border-violet-400/50"
              />
              <input
                type="password"
                autoComplete="new-password"
                placeholder="New password (10+ characters)"
                required
                minLength={10}
                maxLength={200}
                value={next}
                onChange={(e) => setNext(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-sm outline-none focus:border-violet-400/50"
              />
              {error && <p role="alert" className="text-xs text-red-300">{error}</p>}
              <p className="text-[11px] text-foreground/45">You will be logged out on every device and asked to log in again.</p>
              <button type="submit" disabled={busy} className="btn-primary w-full rounded-lg py-1.5 text-sm disabled:opacity-60">
                {busy ? 'Saving…' : 'Change password'}
              </button>
            </form>
          ) : (
            <div className="space-y-1 pt-2">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false)
                  navigate('/privacy')
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-foreground/75 hover:bg-white/5"
              >
                <ShieldCheck className="h-4 w-4" aria-hidden /> Privacy &amp; my data
              </button>
              {!isGuest && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => setChanging(true)}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-foreground/75 hover:bg-white/5"
                >
                  <KeyRound className="h-4 w-4" aria-hidden /> Change password
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                onClick={() => void signOut()}
                className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-red-200/90 hover:bg-red-500/10"
              >
                <LogOut className="h-4 w-4" aria-hidden /> Log out
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
