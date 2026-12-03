/**
 * The working year (FR-ACA-8): the academic year that year-scoped screens show. It defaults
 * to the current year; a different choice is remembered on this device.
 */

import { createContext, useContext } from 'react'

import type { Year } from '@/features/academics/api'

export const WORKING_YEAR_STORAGE_KEY = 'sayeq.workingYear'

export interface WorkingYearValue {
  /** The working year, or null while loading or when no year exists. */
  year: Year | null
  /** Every year, newest first. */
  years: Year[]
  isLoading: boolean
  /** Choose another working year (remembered on this device). */
  setWorkingYear: (yearId: number) => void
}

export const WorkingYearContext = createContext<WorkingYearValue>({
  year: null,
  years: [],
  isLoading: false,
  setWorkingYear: () => {},
})

/** The working year and the means to change it. */
export function useWorkingYear(): WorkingYearValue {
  return useContext(WorkingYearContext)
}

/** The stored choice if that year still exists, else the current year, else the newest. */
export function pickWorkingYear(years: Year[], storedId: number | null): Year | null {
  return (
    years.find((year) => year.id === storedId) ??
    years.find((year) => year.is_current) ??
    years[0] ??
    null
  )
}
