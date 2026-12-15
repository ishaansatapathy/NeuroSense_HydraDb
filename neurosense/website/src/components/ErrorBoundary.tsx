/**
 * A render error in one page shows a calm message with a reload button instead of a blank screen, and is reported
 * to the server log (lib/errorReport.ts).
 */
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { reportError } from '../lib/errorReport'

type State = { failed: boolean }

export default class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    reportError('react', error.message, `${error.stack ?? ''}\n${info.componentStack ?? ''}`)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 px-4 text-center" role="alert">
        <p className="text-lg font-semibold">Something went wrong on this page.</p>
        <p className="max-w-md text-sm text-foreground/60">
          It has been reported. Your saved data is safe. Reloading usually fixes it.
        </p>
        <button type="button" onClick={() => window.location.reload()} className="btn-primary rounded-lg px-4 py-2 text-sm">
          Reload
        </button>
      </div>
    )
  }
}
