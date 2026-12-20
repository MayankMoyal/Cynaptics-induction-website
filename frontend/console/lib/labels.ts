import type { JobStatus } from './types'

export const PIPELINE: JobStatus[] = ['QUEUED', 'FINGERPRINTING', 'INSTALLING', 'SMOKE_TEST', 'RUNNING', 'EVALUATING']

export const STATUS_LABEL: Record<JobStatus, string> = {
  QUEUED: 'Queued',
  FINGERPRINTING: 'Fingerprinting',
  INSTALLING: 'Installing',
  SMOKE_TEST: 'Smoke test',
  RUNNING: 'Running',
  EVALUATING: 'Scoring',
  COMPLETED: 'Completed',
  COMPLETED_HELD: 'Under review',
  FAILED_USER_ERROR: 'Failed (your code)',
  FAILED_PLATFORM_ERROR: 'Failed (platform, refunded)',
  CANCELLED: 'Cancelled',
  INVALIDATED: 'Invalidated',
}

export type Tone = 'cyan' | 'lime' | 'coral' | 'amber' | 'muted'
export const STATUS_TONE: Record<JobStatus, Tone> = {
  QUEUED: 'muted', FINGERPRINTING: 'cyan', INSTALLING: 'cyan', SMOKE_TEST: 'cyan', RUNNING: 'cyan', EVALUATING: 'cyan',
  COMPLETED: 'lime', COMPLETED_HELD: 'amber', FAILED_USER_ERROR: 'coral', FAILED_PLATFORM_ERROR: 'amber',
  CANCELLED: 'muted', INVALIDATED: 'muted',
}

export const isActiveStatus = (s: JobStatus) => PIPELINE.includes(s)

const OUR_SIDE = { title: 'Something went wrong on our side', tip: "Nothing for you to fix. This attempt was refunded and we'll retry it automatically." }

export const ERROR_HELP: Record<string, { title: string; tip: string }> = {
  IMPORT_ERROR: { title: "predictor.py couldn't be imported", tip: 'Check for syntax errors and imports of packages missing from requirements.txt. Run check_submission.py locally.' },
  INIT_ERROR: { title: 'Predictor.__init__ failed', tip: 'Make sure weights load from weights_dir (not an absolute path) and that the device argument is respected.' },
  PREDICT_ERROR: { title: 'predict() raised an error', tip: 'Test predict() on a batch of images of mixed sizes. Watch tensor shapes and dtype conversions.' },
  WRONG_LENGTH: { title: 'Wrong number of labels returned', tip: 'predict(images) must return exactly one label per input image, in order.' },
  UNKNOWN_LABEL: { title: 'A label not in the class list', tip: 'Return label strings exactly as listed in the competition classes (case and spelling matter).' },
  TIMEOUT: { title: 'Ran past the time limit', tip: 'Batch your inference, avoid re-loading weights per call, and use the GPU when the device says cuda.' },
  INSTALL_ERROR: { title: 'requirements.txt failed to install', tip: 'Pin versions that exist on PyPI and drop packages you do not use. Avoid packages that need system libraries.' },
  INVALID_CODE: { title: 'Code failed validation', tip: 'Only the allowed file types may be included. See the submission docs.' },
  INVALID_PREDICTIONS: { title: 'Predictions file was invalid', tip: 'Return a plain list[str]; no numpy arrays, tensors or None values.' },
  PLATFORM_ERROR: OUR_SIDE,
  LEASE_EXPIRED: OUR_SIDE,
  EVALUATOR_ERROR: OUR_SIDE,
}

export const errorHelp = (code: string | null | undefined) =>
  code ? ERROR_HELP[code] || { title: code.replace(/_/g, ' ').toLowerCase(), tip: 'See the docs, or contact the organisers if this keeps happening.' } : null
