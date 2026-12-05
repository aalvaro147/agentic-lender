/* WEB-31: loads the timeline of a loan file that is already shown.
   Returns { loading, events, error }. Nothing is loaded while `file` is null, so the
   timeline of an application the user cannot open is never requested (WEB-26 / D5). */

import { useEffect, useState } from 'react'
import { useAuth } from '../auth/useAuth'
import { getApplicationEvents } from '../services/applicationService'

export function useApplicationEvents(file) {
  const { profile } = useAuth()

  // `forFile` records which loan file the result belongs to (as in useApplication)
  const [result, setResult] = useState({ forFile: null, events: [], error: '' })

  useEffect(() => {
    if (!file) return undefined
    let cancelled = false

    getApplicationEvents(profile, file)
      .then((events) => {
        if (!cancelled) setResult({ forFile: file, events, error: '' })
      })
      .catch(() => {
        if (!cancelled) {
          setResult({
            forFile: file,
            events: [],
            error: 'Could not load the timeline. Please try again later.',
          })
        }
      })

    return () => {
      cancelled = true
    }
  }, [profile, file])

  return { loading: result.forFile !== file, events: result.events, error: result.error }
}
