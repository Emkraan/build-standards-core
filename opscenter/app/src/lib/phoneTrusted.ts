// The words of the trusted devices card (DESIGN.md 12.111, standards/local-ops-app.md section 22), kept apart from the component so a test can check each line
// without a browser.
export const TRUSTED_TITLE = 'Trusted devices'
export const TRUSTED_NOTE = 'A new password also signs every device out. Each use extends a device by 180 days.'
export const TRUSTED_EMPTY = 'No trusted devices. Tick Trust this device when signing in over https.'
export const TRUSTED_COLUMNS = ['Device', 'Last used', 'Trusted until', ''] as const

/** The date a device stays trusted until, as a plain local date. An unknown or unreadable time reads as unknown, never as a date. */
export function trustedUntil(iso: string | null): string {
  if (!iso) return 'unknown'
  const t = Date.parse(iso.length === 10 ? `${iso}T00:00:00` : iso)
  if (Number.isNaN(t)) return 'unknown'
  return new Date(t).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
}

export function signOutTitle(label: string): string {
  return `Sign out ${label}?`
}
export const SIGN_OUT_BODY = 'That device must sign in with the password again.'
export const SIGN_OUT_ALL_TITLE = 'Sign out every trusted device?'
export const SIGN_OUT_ALL_BODY = 'Every phone and laptop must sign in again.'

/** What a sign out came to, said in words. */
export function signedOutMessage(count: number | null): string {
  if (count === null) return 'Signed out.'
  return count === 1 ? 'Signed out 1 device.' : `Signed out ${count} devices.`
}
