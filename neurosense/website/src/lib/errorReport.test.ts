import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reportError, resetErrorReports } from './errorReport'

describe('reportError', () => {
  const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })))

  beforeEach(() => {
    resetErrorReports()
    fetchMock.mockClear()
    vi.stubGlobal('fetch', fetchMock)
    // tests run in Node: a page whose path has odd characters and whose query string holds an id
    vi.stubGlobal('window', { location: { pathname: '/session<x>', search: '?patient=alice' } })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('sends the message, kind and path, never the query string', () => {
    expect(reportError('error', 'x is undefined', 'at Session.tsx:10')).toBe(true)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/client-error')
    const body = JSON.parse(String(init.body))
    expect(body).toMatchObject({ kind: 'error', message: 'x is undefined', path: '/sessionx' })
    expect(String(init.body)).not.toContain('alice')
  })

  it('sends each message once and caps the reports per page load', () => {
    reportError('error', 'same')
    expect(reportError('error', 'same')).toBe(false)
    for (let i = 0; i < 20; i++) reportError('error', `m${i}`)
    expect(fetchMock.mock.calls.length).toBe(8)
  })

  it('trims what it sends', () => {
    reportError('react', 'm'.repeat(900), 's'.repeat(9000))
    const body = JSON.parse(String((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body))
    expect(body.message.length).toBe(500)
    expect(body.stack.length).toBe(4000)
  })
})
