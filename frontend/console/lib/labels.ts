/** One set of status words and colours for the portal and the console. The CLI uses the same words (sdk/cynaptics/ui.py). */
export type Tone = 'cyan' | 'lime' | 'coral' | 'amber' | 'muted'

const STATUS: Record<string, [string, Tone]> = {
  // Submissions and jobs
  QUEUED: ['Queued', 'muted'], FINGERPRINTING: ['Checking', 'cyan'], INSTALLING: ['Installing', 'cyan'], SMOKE_TEST: ['Test run', 'cyan'],
  RUNNING: ['Running on GPU', 'cyan'], EVALUATING: ['Scoring', 'cyan'], COMPLETED: ['Completed', 'lime'], COMPLETED_HELD: ['Under review', 'amber'],
  FAILED_USER_ERROR: ['Failed (code)', 'coral'], FAILED_PLATFORM_ERROR: ['Failed (platform)', 'amber'], CANCELLED: ['Cancelled', 'muted'], INVALIDATED: ['Invalidated', 'muted'],
  // Integrity cases
  OPEN: ['Open', 'amber'], UNDER_REVIEW: ['Under review', 'cyan'], CONFIRMED: ['Confirmed', 'coral'], DISMISSED: ['Dismissed', 'muted'],
  // Students, announcements and shortlists
  active: ['Active', 'lime'], disqualified: ['Disqualified', 'coral'], banned: ['Banned', 'coral'],
  draft: ['Draft', 'muted'], scheduled: ['Scheduled', 'cyan'], published: ['Published', 'lime'], archived: ['Archived', 'muted'], unpublished: ['Unpublished', 'muted'],
  info: ['Info', 'cyan'], warning: ['Warning', 'amber'], critical: ['Critical', 'coral'],
}

export function statusLabel(status: string) {
  const text = STATUS[status]?.[0] ?? status.replace(/_/g, ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}
export const statusTone = (status: string): Tone => STATUS[status]?.[1] ?? 'muted'

const OUR_SIDE = { title: 'Something went wrong on our side', tip: "Nothing for you to fix. This attempt was refunded and we'll retry it automatically." }

export const ERROR_HELP: Record<string, { title: string; tip: string }> = {
  IMPORT_ERROR: { title: "predictor.py couldn't be imported", tip: 'Check for syntax errors and imports of packages missing from requirements.txt. Run check_submission.py locally.' },
  INIT_ERROR: { title: 'Predictor.__init__ failed', tip: 'Make sure weights load from weights_dir (not an absolute path) and that the device argument is respected.' },
  PREDICT_ERROR: { title: 'predict() raised an error', tip: 'Test predict() on a batch of images of mixed sizes. Watch tensor shapes and dtype conversions.' },
  WRONG_LENGTH: { title: 'Wrong number of labels returned', tip: 'predict(images) must return exactly one label per input image, in order.' },
  UNKNOWN_LABEL: { title: 'A label not in the class list', tip: 'Return label strings exactly as listed in the competition classes (case and spelling matter).' },
  TIMEOUT: { title: 'Ran past the time limit', tip: 'Batch your inference, avoid re-loading weights per call, and use the GPU when the device says cuda.' },
  OOM: { title: 'Ran out of memory', tip: 'Use a smaller model or batch size, and load the weights once.' },
  INSTALL_ERROR: { title: 'requirements.txt failed to install', tip: 'Pin versions that exist on PyPI and drop packages you do not use. Avoid packages that need system libraries.' },
  INVALID_CODE: { title: 'Code failed validation', tip: 'Only the allowed file types may be included. See the submission docs.' },
  INVALID_PREDICTIONS: { title: 'Predictions file was invalid', tip: 'Return a plain list[str]; no numpy arrays, tensors or None values.' },
  PLATFORM_ERROR: OUR_SIDE,
  LEASE_EXPIRED: OUR_SIDE,
  EVALUATOR_ERROR: OUR_SIDE,
}

/** Plain-language help for an error code, or null when there is no code. */
export const errorHelp = (code: string | null | undefined) =>
  code ? ERROR_HELP[code] || { title: code.replace(/_/g, ' ').toLowerCase(), tip: 'Contact the organisers if this keeps happening.' } : null
