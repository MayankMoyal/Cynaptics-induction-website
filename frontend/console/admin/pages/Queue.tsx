import { AdminTitle } from '../AdminApp'
import { DataTable } from '../components/DataTable'
import { SubmissionActions } from './Submissions'

export default function Queue() {
  return (
    <div>
      <AdminTitle title="Queue" sub="Jobs waiting for the GPU or running on it. Higher priority runs first." />
      <DataTable section="queue" defaultColumns={['submission_id', 'kind', 'status', 'priority', 'attempts', 'locked_by', 'lease_until']}
        actions={(r) => <SubmissionActions id={String(r.submission_id ?? r.id)} />} />
    </div>
  )
}
