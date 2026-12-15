import { useEffect } from 'react'

/**
 * Fades elements marked `data-reveal` in as they scroll into view. One IntersectionObserver for the whole page,
 * each element revealed once, pure CSS transitions (index.css): nothing runs on scroll, so it stays fast.
 * Stagger with style={{ '--d': '80ms' }}. Reduced-motion users see everything immediately (index.css).
 */
export function useReveal(deps: unknown[] = []) {
  useEffect(() => {
    const items = Array.from(document.querySelectorAll<HTMLElement>('[data-reveal]:not(.is-in)'))
    if (!('IntersectionObserver' in window)) {
      items.forEach((el) => el.classList.add('is-in'))
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add('is-in')
            io.unobserve(e.target)
          }
        }
      },
      { threshold: 0.12, rootMargin: '0px 0px -6% 0px' },
    )
    items.forEach((el) => io.observe(el))
    return () => io.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}
