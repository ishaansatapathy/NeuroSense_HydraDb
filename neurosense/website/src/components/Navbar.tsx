import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Menu, X, Languages, Brain } from 'lucide-react'
import { hasCompletedScan } from '../lib/sessionGate'
import { LANGUAGES, useI18n, type Lang } from '../lib/i18n'
import PatientSwitcher from './PatientSwitcher'
import UserMenu from './UserMenu'
import { useAuth } from '../lib/auth'

const PAGE_LINKS = [
  { label: 'Home', to: '/' },
  { label: 'Scan', to: '/scan' },
  { label: 'Brain', to: '/brain' },
  { label: 'Rehab Plan', to: '/rehab' },
  { label: 'Session', to: '/session' },
  { label: 'Dashboard', to: '/dashboard' },
  { label: 'Assistant', to: '/assistant' },
]

export default function Navbar() {
  const [scrolled, setScrolled] = useState(false)
  const [scanDone, setScanDone] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const { lang, setLang } = useI18n()
  const { user } = useAuth()
  const staff = user?.role === 'admin' || user?.role === 'therapist'
  const links = staff ? [...PAGE_LINKS, { label: 'Clinic', to: '/clinic' }] : PAGE_LINKS

  useEffect(() => {
    const handler = () => setScrolled(window.scrollY > 24)
    window.addEventListener('scroll', handler, { passive: true })
    return () => window.removeEventListener('scroll', handler)
  }, [])

  useEffect(() => {
    const refresh = () => setScanDone(hasCompletedScan())
    refresh()
    window.addEventListener('nh-scan-saved', refresh)
    return () => window.removeEventListener('nh-scan-saved', refresh)
  }, [location.pathname])

  useEffect(() => {
    const id = requestAnimationFrame(() => setMobileOpen(false))
    return () => cancelAnimationFrame(id)
  }, [location.pathname])

  return (
    <nav
      className={`sticky top-0 z-50 w-full transition-all duration-500 ${
        scrolled
          ? 'border-b border-white/[0.07] bg-[#09090a]/80 backdrop-blur-xl'
          : 'border-b border-white/[0.05] bg-[#09090a]/60 backdrop-blur-md'
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-2.5 md:px-6">
        <Link to="/" className="flex items-center gap-2" aria-label="RehabTwin home">
          <span className="flex h-6 w-6 items-center justify-center rounded-md border border-white/15 bg-white/[0.04]">
            <Brain className="h-3.5 w-3.5 text-zinc-200" aria-hidden />
          </span>
          <span className="font-display text-[1.3rem] leading-none text-zinc-100">RehabTwin</span>
        </Link>

        {/* Desktop links */}
        <div className="hidden items-center gap-1 md:flex">
          {links.map((link) => {
            const needsScan = link.label === 'Session' || link.label === 'Rehab Plan'
            const active = location.pathname === link.to
            return (
              <Link
                key={link.label}
                to={link.to}
                title={needsScan && !scanDone ? 'Upload a brain scan first' : undefined}
                className={`relative whitespace-nowrap px-3 py-2 rounded-lg text-sm transition-all duration-300 xl:px-4 ${
                  active
                    ? 'font-semibold text-foreground bg-white/8'
                    : 'text-foreground/60 hover:text-foreground hover:bg-white/5'
                }`}
              >
                {link.label}
                {needsScan && !scanDone && (
                  <span className="ml-1.5 inline-block w-1.5 h-1.5 rounded-full bg-yellow-400/80" title="Scan required" />
                )}
                {active && (
                  <span className="absolute bottom-0 left-1/2 -translate-x-1/2 w-4 h-0.5 rounded-full bg-gradient-to-r from-indigo-500 to-purple-500" />
                )}
              </Link>
            )
          })}
        </div>

        <div className="flex items-center gap-3">
          <PatientSwitcher />
          <label className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2 py-1.5 text-sm text-foreground/70">
            <Languages className="w-4 h-4" aria-hidden />
            <span className="sr-only">Language</span>
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
              className="bg-transparent outline-none cursor-pointer [&>option]:bg-neutral-900"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
          <UserMenu />

          {/* Mobile menu button */}
          <button
            onClick={() => setMobileOpen(!mobileOpen)}
            className="md:hidden p-2 rounded-lg hover:bg-white/5 transition-colors"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile menu */}
      <div
        className={`md:hidden overflow-hidden transition-all duration-400 ${
          mobileOpen ? 'max-h-80 opacity-100' : 'max-h-0 opacity-0'
        }`}
      >
        <div className="px-6 pb-6 space-y-1">
          {links.map((link) => {
            const needsScan = link.label === 'Session' || link.label === 'Rehab Plan'
            const active = location.pathname === link.to
            return (
              <Link
                key={link.label}
                to={link.to}
                title={needsScan && !scanDone ? 'Upload a brain scan first' : undefined}
                className={`block px-4 py-3 rounded-xl text-sm transition-all duration-300 ${
                  active
                    ? 'font-semibold text-foreground bg-white/8'
                    : 'text-foreground/60 hover:text-foreground hover:bg-white/5'
                }`}
              >
                {link.label}
                {needsScan && !scanDone && (
                  <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded-full border border-yellow-500/25 bg-yellow-500/10 text-yellow-300/80 align-middle">
                    Scan first
                  </span>
                )}
              </Link>
            )
          })}
        </div>
      </div>

      {/* Gradient bottom border */}
      <div
        className="mx-auto h-px w-full max-w-[calc(100%-3rem)] bg-gradient-to-r from-transparent via-purple-500/15 to-transparent md:max-w-[calc(100%-4rem)]"
        aria-hidden
      />
    </nav>
  )
}
