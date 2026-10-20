import { type ClassValue, clsx } from 'clsx'

export function cn(...inputs: ClassValue[]) {
  return clsx(inputs)
}

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

export function languageLabel(code: string): string {
  return { en: 'English', hi: 'Hindi', te: 'Telugu' }[code] ?? code
}

/** Convert a base64 audio string to an HTMLAudioElement and play it.
 *  Returns a Promise that resolves when playback finishes. */
export function playAudioBase64(b64: string, mime: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (!b64) { resolve(); return }
    const url = `data:${mime};base64,${b64}`
    const audio = new Audio(url)
    audio.onended = () => resolve()
    audio.onerror = reject
    audio.play().catch(reject)
  })
}
