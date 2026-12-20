export interface Profile { display_name: string; full_name: string; roll_number: string }
export type ProfileErrors = Partial<Record<keyof Profile, string>>

export function validateProfile(p: Profile): ProfileErrors {
  const e: ProfileErrors = {}
  const dn = p.display_name.trim()
  if (dn.length < 2 || dn.length > 40) e.display_name = 'Display name must be 2–40 characters.'
  else if (/[\r\n]/.test(p.display_name)) e.display_name = 'Display name must be a single line.'
  const fn = p.full_name.trim()
  if (fn.length < 2 || fn.length > 100) e.full_name = 'Full name must be 2–100 characters.'
  const rn = p.roll_number.trim()
  if (!/^[A-Za-z0-9-]{3,32}$/.test(rn)) e.roll_number = 'Roll number must be 3–32 letters, numbers or hyphens.'
  return e
}
