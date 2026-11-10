/** Warn before losing a sent assumption request whose result is still unknown.
 * SPA navigation preserves memory; this guard covers document refresh/close only.
 * Other features (including History) keep their existing lifecycle behavior.
 */
export function installFinancialUnload(target: Window, pending: () => Iterable<string>) {
  const guard = (event: BeforeUnloadEvent) => {
    if (![...pending()].some(key => key.startsWith('finance-income:') || key.startsWith('finance-liabilities:'))) return
    event.preventDefault()
    event.returnValue = ''
  }
  target.addEventListener('beforeunload', guard)
  return () => target.removeEventListener('beforeunload', guard)
}
