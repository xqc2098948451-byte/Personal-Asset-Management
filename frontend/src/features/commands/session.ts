import { onBeforeUnmount } from 'vue'
import { api } from '../../api/client'

export function useCommandSession() {
  let mounted = true
  onBeforeUnmount(() => { mounted = false })
  const alive = () => mounted
  function capture(epoch = api.state.sessionEpoch) {
    return () => alive() && epoch === api.state.sessionEpoch
  }
  return { alive, capture }
}
