import { createContext, useContext } from 'react'
import { useStore } from 'zustand'
import type { ApiClient } from '../api/types'
import type { StudioState, StudioStore } from './store'

export const StudioContext = createContext<{ store: StudioStore; client: ApiClient } | null>(null)

function useCtx() {
  const c = useContext(StudioContext)
  if (!c) throw new Error('StudioContext missing')
  return c
}
export function useStudio<T>(selector: (s: StudioState) => T): T {
  return useStore(useCtx().store, selector)
}
export const useStudioStore = () => useCtx().store
