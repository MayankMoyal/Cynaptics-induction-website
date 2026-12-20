import { AdminTitle, SubNav } from '../AdminApp'
import { DataTable } from '../components/DataTable'
import { SubmissionActions } from './Submissions'

export default function Queue() {
  return (
    <div>
      <SubNav group="submissions" />
      <AdminTitle title="Queue" />
      <DataTable section="queue" actions={(r) => <SubmissionActions id={String(r.submission_id ?? r.id)} only={undefined} />} />
    </div>
  )
}
