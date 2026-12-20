export type Role = 'student' | 'admin' | 'super_admin'
export type UserStatus = 'active' | 'suspended' | 'banned' | 'disqualified' | string

export interface Me {
  uid: string
  email: string
  display_name: string | null
  full_name: string | null
  roll_number: string | null
  status: UserStatus
  role: Role
}

export interface Competition {
  start: number
  end: number
  maintenance: boolean
  paused: boolean
  frozen: boolean
  revealed: boolean
  classes: string[]
  metric: string
  max_zip_mb: number
  max_unzipped_mb: number
  quota: number
  submission_window_hours: number
}

export interface Quota { remaining: number; hours: number }

export type JobStatus =
  | 'QUEUED' | 'FINGERPRINTING' | 'INSTALLING' | 'SMOKE_TEST' | 'RUNNING' | 'EVALUATING'
  | 'COMPLETED' | 'COMPLETED_HELD' | 'FAILED_USER_ERROR' | 'FAILED_PLATFORM_ERROR'
  | 'CANCELLED' | 'INVALIDATED'

export interface ActiveJob { id: number; status: JobStatus; held: boolean; ahead: number; eta_s: number | null }

export interface BoardRow {
  rank: number
  display_name: string
  score: number
  macro_f1: number
  created_at: number
  history: number[]
}

export interface MyRank extends BoardRow {}

export interface Announcement {
  id: number
  title: string
  body_md: string
  level: 'info' | 'warning' | 'critical'
  pinned: boolean
  publish_at: number
  read_at: number | null
}

export interface Notification {
  id: number
  kind: 'organiser' | 'results' | string
  title: string
  body: string
  read_at: number | null
  created_at: number
}

export interface ResultList {
  id: number
  name: string
  message_md: string
  version: number
  names: string[]
  selected: boolean
}

export interface SubmissionRow {
  id: number
  submission_uuid: string
  status: JobStatus
  held: boolean
  created_at: number
  error_code: string | null
  refunded: boolean
  public_score: number | null
}

export interface ClassMetrics { precision: number; recall: number; f1: number; support: number }
export interface Report {
  accuracy: number
  macro_f1: number
  weighted_f1: number
  confusion: number[][]
  per_class: Record<string, ClassMetrics>
}
export type StageTimings = Record<string, { seconds?: number; peak_gpu_mem_mb?: number } | number>

export interface SubmissionDetail {
  id: number
  submission_uuid: string
  status: JobStatus
  held: boolean
  error_code: string | null
  refunded: boolean
  created_at: number
  finished_at: number | null
  report: Report | null
  timings: StageTimings | null
  private?: Report | null
}

export interface SubmissionLogs { stage: string | null; code: string | null; timings: StageTimings | null }

export interface UploadInit { id: string; chunk_size: number }
export interface UploadComplete { id: number; submission_uuid: string; warnings: string[] }
