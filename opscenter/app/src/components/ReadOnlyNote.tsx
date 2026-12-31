// Said once at the top of a Work tracking list whose server answered `read_only` (DESIGN.md 12.74). The page never guesses:
// the server states it, and the page then draws no control that has no route behind it.
export function ReadOnlyNote() {
  return (
    <p className="jr-lede" role="note">
      This list is read only. It comes from data files on this host, so nothing can be changed from here.
    </p>
  )
}
