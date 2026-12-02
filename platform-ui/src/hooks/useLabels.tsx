import { BilingualText } from '../components/BilingualText'
import type { Labeler } from '../types'
import type { LanguageMode } from '../types'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

export function useLabels(mode: LanguageMode): Labeler & { changeLanguage: (mode: LanguageMode) => void } {
  const { t, i18n } = useTranslation()

  return useMemo(() => {
    const fixedEn = i18n.getFixedT('en')
    const fixedZh = i18n.getFixedT('zh')

    return {
      mode,
      changeLanguage: (next: LanguageMode) => {
        const nextLng = next === 'zh' ? 'zh' : 'en'
        if (i18n.language !== nextLng) void i18n.changeLanguage(nextLng)
      },
      text: (key: string, options?: Record<string, unknown>) => {
        if (mode === 'both') return `${fixedEn(key, options)} / ${fixedZh(key, options)}`
        return t(key, options)
      },
      node: (key: string, options?: Record<string, unknown>) => {
        if (mode === 'both') return <BilingualText en={fixedEn(key, options)} zh={fixedZh(key, options)} />
        return t(key, options)
      },
    }
  }, [i18n, mode, t])
}
