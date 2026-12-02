

export function BilingualText({ en, zh }: { en: string; zh: string }) {
  return <span className="bilingual"><span>{en}</span><small>{zh}</small></span>
}
