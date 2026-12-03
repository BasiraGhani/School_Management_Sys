import { useCallback, useMemo, useState, type ReactNode } from 'react'

import { useAllYears } from '@/features/academics/api'
import {
  WORKING_YEAR_STORAGE_KEY,
  WorkingYearContext,
  pickWorkingYear,
  type WorkingYearValue,
} from '@/features/academics/workingYear'
import { useCurrentUser } from '@/lib/auth/context'
import { readPreference, writePreference } from '@/lib/storage'

function storedYearId(): number | null {
  const stored = Number(readPreference(WORKING_YEAR_STORAGE_KEY))
  return Number.isSafeInteger(stored) && stored > 0 ? stored : null
}

/** Supplies `useWorkingYear()` to the signed-in part of the app. */
export function WorkingYearProvider({ children }: { children: ReactNode }) {
  const { permissions } = useCurrentUser()
  const years = useAllYears({ enabled: permissions.includes('academics:read') })
  const [chosenId, setChosenId] = useState(storedYearId)

  const setWorkingYear = useCallback((yearId: number) => {
    setChosenId(yearId)
    writePreference(WORKING_YEAR_STORAGE_KEY, String(yearId))
  }, [])

  const value = useMemo<WorkingYearValue>(() => {
    const list = years.data?.items ?? []
    return {
      year: pickWorkingYear(list, chosenId),
      years: list,
      isLoading: years.isPending && years.fetchStatus !== 'idle',
      setWorkingYear,
    }
  }, [years.data, years.isPending, years.fetchStatus, chosenId, setWorkingYear])

  return <WorkingYearContext value={value}>{children}</WorkingYearContext>
}
