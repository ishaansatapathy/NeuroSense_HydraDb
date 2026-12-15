import { useEffect, useRef } from 'react'
import { BrowserRouter, Routes, Route, Outlet, Navigate, useLocation } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import Navbar from './components/Navbar'
import { disarmSession } from './lib/sessionGate'
import ScrollProgress from './components/ScrollProgress'
import ScanUpload from './pages/ScanUpload'
import Landing from './pages/Landing'
import Session from './pages/Session'
import Dashboard from './pages/Dashboard'
import BrainVisualization from './pages/BrainVisualization'
import RehabPlan from './pages/RehabPlan'
import I18nProvider from './components/I18nProvider'
import Login from './pages/Login'
import Clinic from './pages/Clinic'
import Assistant from './pages/Assistant'
import Privacy from './pages/Privacy'
import ConsentGate from './components/ConsentGate'
import { AuthProvider, useAuth } from './lib/auth'

/**
 * Watches route changes and disarms the session gate whenever the user
 * navigates AWAY from /session. Safe under React Strict Mode because it only
 * reacts to pathname transitions, never on mount alone.
 */
function SessionGateWatcher() {
  const location = useLocation()
  const prevPathRef = useRef<string | null>(null)

  useEffect(() => {
    const prev = prevPathRef.current
    const curr = location.pathname
    if (prev === null) {
      // First load of the app in this tab. The only legitimate entry that
      // can already be armed is /scan (user is mid-flow). Any other landing
      // page — including /session itself — clears the armed flag so the
      // gate re-fires and forces "Scan → Start Rehab Session" again.
      if (curr !== '/scan') {
        disarmSession()
      }
    } else if (prev === '/session' && curr !== '/session') {
      disarmSession()
    }
    prevPathRef.current = curr
  }, [location.pathname])

  return null
}

/** The app pages hold patient data, so they need a login; the landing page and /login do not. */
function RequireAuth() {
  const { user, status, refresh } = useAuth()
  const location = useLocation()
  if (status === 'loading') {
    return (
      <div className="flex min-h-screen items-center justify-center text-foreground/50" role="status">
        <Loader2 className="h-6 w-6 animate-spin" aria-hidden />
        <span className="sr-only">Loading</span>
      </div>
    )
  }
  if (status === 'offline') {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 px-4 text-center" role="alert">
        <p className="text-foreground/70">The RehabTwin server cannot be reached right now.</p>
        <button type="button" onClick={() => void refresh()} className="btn-primary rounded-lg px-4 py-2 text-sm">
          Try again
        </button>
      </div>
    )
  }
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return <PageShell />
}

function PageShell() {
  return (
    <>
      <ScrollProgress />
      <Navbar />
      <ConsentGate />
      <div className="page-enter">
        <Outlet />
      </div>
    </>
  )
}

export default function App() {
  return (
    <I18nProvider>
    <AuthProvider>
    <BrowserRouter>
      <SessionGateWatcher />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route element={<RequireAuth />}>
          <Route path="scan" element={<ScanUpload />} />
          <Route path="rehab" element={<RehabPlan />} />
          <Route path="session" element={<Session />} />
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="brain" element={<BrainVisualization />} />
          <Route path="clinic" element={<Clinic />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="privacy" element={<Privacy />} />
        </Route>
      </Routes>
    </BrowserRouter>
    </AuthProvider>
    </I18nProvider>
  )
}
