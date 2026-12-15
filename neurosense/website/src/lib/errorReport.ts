/**
 * Browser errors go to the server log (POST /api/client-error) next to the request logs, so a crash on a patient's
 * laptop is visible without asking them for a screenshot. Only the message, a trimmed stack and the page path are sent:
 * never the query string, form contents or anything from the page. At most a few reports per page load, each message
 * once.
 */
const MAX_REPORTS = 8
const sent = new Set<string>()

export type ErrorKind = 'error' | 'unhandledrejection' | 'react'

/** Visible for tests: forget what was sent in this page load. */
export function resetErrorReports(): void {
  sent.clear()
}

export function reportError(kind: ErrorKind, message: string, stack = ''): boolean {
  const msg = (message || 'Unknown error').slice(0, 500)
  const key = `${kind}:${msg}`
  if (sent.has(key) || sent.size >= MAX_REPORTS) return false
  sent.add(key)
  const body = JSON.stringify({
    kind,
    message: msg,
    stack: stack.slice(0, 4000),
    path: window.location.pathname.replace(/[^A-Za-z0-9/_-]/g, '').slice(0, 200),
    version: String(import.meta.env.VITE_APP_VERSION ?? ''),
  })
  try {
    void fetch(`${import.meta.env.VITE_API_URL ?? ''}/api/client-error`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
      keepalive: true,
      credentials: 'same-origin',
    }).catch(() => {})
  } catch {
    /* reporting must never throw */
  }
  return true
}

/** Uncaught errors and unhandled promise rejections anywhere in the app. */
export function installGlobalErrorReporting(): void {
  window.addEventListener('error', e => {
    reportError('error', e.message, e.error instanceof Error ? (e.error.stack ?? '') : '')
  })
  window.addEventListener('unhandledrejection', e => {
    const r = e.reason
    reportError('unhandledrejection', r instanceof Error ? r.message : String(r), r instanceof Error ? (r.stack ?? '') : '')
  })
}
