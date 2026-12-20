import {createContext,useContext} from 'react'
export const Identity=createContext({role:'',email:''})
export const useMe=()=>useContext(Identity)
// Keep API role identifiers intact for permission checks.
export function roleLabel(role: unknown) {
  switch (role) {
    case 'super_admin': return 'Owner'
    case 'admin': return 'Admin'
    case 'student': return 'Student'
    default: return String(role ?? '—')
  }
}
