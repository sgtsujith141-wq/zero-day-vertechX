/**
 * QR decoding for the offline release token (Phase 2 item 3).
 * Native BarcodeDetector where the browser has it (Chrome on macOS/Android); otherwise the bundled jsQR decoder
 * (Apache-2.0, loaded from this build as a lazy chunk: no CDN, works with no internet). Safari on macOS, Firefox
 * and Chrome on Windows/Linux have no BarcodeDetector.
 */

type Detector = { detect: (src: CanvasImageSource) => Promise<Array<{ rawValue: string }>> }

function nativeDetector(): Detector | null {
  const D = (globalThis as unknown as { BarcodeDetector?: new (o: { formats: string[] }) => Detector }).BarcodeDetector
  if (!D) return null
  try {
    return new D({ formats: ['qr_code'] })
  } catch {
    return null
  }
}

type JsQR = typeof import('jsqr').default
let jsqr: JsQR | null = null
async function loadJsQR(): Promise<JsQR> {
  if (!jsqr) jsqr = (await import('jsqr')).default
  return jsqr
}

export function decoderName(): string {
  return nativeDetector() ? 'native BarcodeDetector' : 'bundled jsQR decoder'
}

/** Decode a QR from pixels (camera frame or uploaded image). Returns null when no QR is found. */
export async function decodeFrom(src: HTMLVideoElement | HTMLImageElement | ImageBitmap, canvas: HTMLCanvasElement): Promise<string | null> {
  const native = nativeDetector()
  if (native) {
    try {
      const codes = await native.detect(src)
      if (codes.length) return codes[0]!.rawValue.trim()
    } catch {
      /* fall through to jsQR */
    }
  }
  const w = 'videoWidth' in src ? src.videoWidth : 'naturalWidth' in src ? src.naturalWidth : src.width
  const h = 'videoHeight' in src ? src.videoHeight : 'naturalHeight' in src ? src.naturalHeight : src.height
  if (!w || !h) return null
  // Downscale very large photos: jsQR is fast enough up to ~1600 px on the long side.
  const scale = Math.min(1, 1600 / Math.max(w, h))
  canvas.width = Math.round(w * scale)
  canvas.height = Math.round(h * scale)
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return null
  ctx.drawImage(src, 0, 0, canvas.width, canvas.height)
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height)
  const decode = await loadJsQR()
  const r = decode(img.data, img.width, img.height, { inversionAttempts: 'attemptBoth' })
  return r?.data.trim() || null
}

export async function decodeFile(file: File, canvas: HTMLCanvasElement): Promise<string | null> {
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.src = url
    await img.decode()
    return await decodeFrom(img, canvas)
  } finally {
    URL.revokeObjectURL(url)
  }
}

/** Shape check before sending: the token is Base64 of <= 200 raw bytes. */
export function tokenShape(t: string): { ok: boolean; message: string | null } {
  const s = t.replace(/\s/g, '')
  if (!s) return { ok: false, message: null }
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(s)) return { ok: false, message: 'Only Base64 characters (A–Z, a–z, 0–9, +, /, =) are allowed.' }
  if (s.length % 4 !== 0) return { ok: false, message: `${s.length} characters: a complete token has a multiple of 4 characters (normally 132).` }
  if (s.length > 268) return { ok: false, message: 'Too long for a release token (at most 200 bytes).' }
  return { ok: true, message: null }
}
