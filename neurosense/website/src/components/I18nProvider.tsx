import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { buildI18nValue, I18nContext, readStoredLang, STORAGE_KEY, type Lang } from '../lib/i18n'

export default function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readStoredLang)

  const setLang = useCallback((l: Lang) => {
    setLangState(l)
    try {
      localStorage.setItem(STORAGE_KEY, l)
    } catch {
      /* storage blocked */
    }
  }, [])

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const value = useMemo(() => buildI18nValue(lang, setLang), [lang, setLang])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}
