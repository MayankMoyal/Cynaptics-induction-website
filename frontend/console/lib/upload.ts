import JSZip from 'jszip'
import { api, ApiError, request } from '../api'
import type { UploadComplete, UploadInit } from './types'

export interface UploadProgress { sent: number; total: number; bytesPerSec: number; etaS: number | null; phase: 'uploading' | 'validating' | 'busy'; retryIn?: number; message?: string }

const PARALLEL = 3
const MAX_TRIES = 5
const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((res, rej) => {
    const t = setTimeout(res, ms)
    signal?.addEventListener('abort', () => { clearTimeout(t); rej(new DOMException('aborted', 'AbortError')) })
  })

async function putChunk(id: string, n: number, blob: Blob, signal?: AbortSignal) {
  for (let attempt = 1; ; attempt++) {
    try {
      // Raw binary body: no JSON content type.
      await request(`/uploads/${id}/chunks/${n}`, { method: 'PUT', raw: blob, signal, headers: { 'Content-Type': 'application/octet-stream' } })
      return
    } catch (e) {
      if ((e as Error).name === 'AbortError') throw e
      const err = e as ApiError
      const retriable = err.status === 0 || err.status === 400 || err.status === 413 || err.status === 429 || err.status >= 500
      if (!retriable || attempt >= MAX_TRIES) throw err
      const wait = err.retryAfter != null ? err.retryAfter * 1000 : Math.min(8000, 500 * 2 ** (attempt - 1)) + Math.random() * 250
      await sleep(wait, signal)
    }
  }
}

/**
 * The chunked upload protocol:
 *   POST /uploads/init {size_bytes} -> {id, chunk_size}
 *   PUT  /uploads/{id}/chunks/{n}   (up to 3 in parallel, retried with backoff)
 *   POST /uploads/{id}/complete     -> 202 {id, submission_uuid, warnings}
 * complete is idempotent, so it is retried after network drops, and a 409 "Missing chunk i"
 * re-sends chunk i and calls complete again.
 */
export async function uploadSubmission(file: File, onProgress: (p: UploadProgress) => void, signal?: AbortSignal): Promise<UploadComplete> {
  const init = await api.post<UploadInit>('/uploads/init', { size_bytes: file.size }, { signal })
  const size = init.chunk_size || 8 * 1024 * 1024
  const count = Math.max(1, Math.ceil(file.size / size))
  const slice = (n: number) => file.slice(n * size, Math.min(file.size, (n + 1) * size))
  const started = performance.now()
  let sent = 0
  const report = () => {
    const secs = (performance.now() - started) / 1000
    const bps = secs > 0.2 ? sent / secs : 0
    onProgress({ sent, total: file.size, bytesPerSec: bps, etaS: bps ? (file.size - sent) / bps : null, phase: 'uploading' })
  }
  report()

  let next = 0
  const worker = async () => {
    while (next < count) {
      const n = next++
      const blob = slice(n)
      await putChunk(init.id, n, blob, signal)
      sent += blob.size
      report()
    }
  }
  await Promise.all(Array.from({ length: Math.min(PARALLEL, count) }, worker))

  const validating = () => onProgress({ sent: file.size, total: file.size, bytesPerSec: 0, etaS: 0, phase: 'validating' })
  validating()
  for (let attempt = 1; ; attempt++) {
    try {
      return await api.post<UploadComplete>(`/uploads/${init.id}/complete`, undefined, { signal })
    } catch (e) {
      if ((e as Error).name === 'AbortError') throw e
      const err = e as ApiError
      if (attempt >= MAX_TRIES + 3) throw err
      const missing = err.status === 409 && /missing chunk\s+(\d+)/i.exec(err.message)
      if (missing) {
        const n = Number(missing[1])
        await putChunk(init.id, n, slice(n), signal)
        continue
      }
      if ((err.status === 503 || err.status === 429) && err.retryAfter != null && !/limit/i.test(err.message)) {
        // "Queue full" / "Storage busy": count down, then retry complete (it is idempotent).
        for (let left = err.retryAfter; left > 0; left--) {
          onProgress({ sent: file.size, total: file.size, bytesPerSec: 0, etaS: null, phase: 'busy', retryIn: left, message: err.message })
          await sleep(1000, signal)
        }
        validating()
        continue
      }
      if (err.status === 0 || err.status >= 500) {
        await sleep(Math.min(8000, 800 * 2 ** (attempt - 1)), signal)
        continue
      }
      throw err
    }
  }
}

export interface ZipCheck { ok: boolean; problems: string[]; root: string }
const REQUIRED = ['manifest.yaml', 'predictor.py', 'requirements.txt']

/** Peeks inside the zip. A single wrapping folder is allowed. */
export async function inspectZip(file: File): Promise<ZipCheck> {
  try {
    const zip = await JSZip.loadAsync(file)
    const names = Object.keys(zip.files).filter((n) => !n.startsWith('__MACOSX/') && !n.endsWith('.DS_Store'))
    const tops = new Set(names.map((n) => n.split('/')[0]))
    let root = ''
    if (tops.size === 1) {
      const only = [...tops][0]
      if (names.some((n) => n.startsWith(only + '/'))) root = only + '/'
    }
    const has = (p: string) => names.includes(root + p)
    const problems = REQUIRED.filter((r) => !has(r)).map((r) => `Missing ${r}`)
    if (!names.some((n) => n.startsWith(root + 'weights/'))) problems.push('Missing weights/ folder')
    return { ok: problems.length === 0, problems, root }
  } catch {
    return { ok: false, problems: ["This doesn't look like a valid .zip file."], root: '' }
  }
}
