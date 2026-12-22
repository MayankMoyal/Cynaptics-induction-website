export interface Competition {
  start: number
  end: number
  maintenance: boolean
  paused: boolean
  frozen: boolean
  revealed: boolean
  /** Students see rankings only while open. opens_at is when a closed leaderboard opens by itself (0: not scheduled). */
  leaderboard: { open: boolean; opens_at: number }
  classes: string[]
  metric: string
  max_zip_mb: number
  max_unzipped_mb: number
  quota: number
  submission_window_hours: number
}

export interface UploadInit { id: string; chunk_size: number }
export interface UploadComplete { id: number; submission_uuid: string; warnings: string[] }
