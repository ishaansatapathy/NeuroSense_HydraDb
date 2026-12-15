/**
 * Where to go after logging in. Only same-site paths are allowed, so a crafted `?next=` link cannot send someone
 * to another website (`//evil.example`, `/\evil.example` and absolute URLs all fall back to the dashboard).
 */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\') || next.startsWith('/login')) {
    return '/dashboard'
  }
  return next
}
