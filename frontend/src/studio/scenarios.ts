import type { Scenario } from '../generated/contracts'
import summer from '../../../fixtures/summer.json'
import winter from '../../../fixtures/winter.json'
import summerFault from '../../../fixtures/summer_fault.json'

export const BUNDLED_SCENARIOS: Scenario[] = [summer, winter, summerFault] as unknown as Scenario[]

export const CONTROLLERS = ['fixed', 'pmv', 'physics', 'linear', 'rf', 'mlp'] as const
export const ML_CONTROLLERS: readonly string[] = ['linear', 'rf', 'mlp']
export const SPEEDS = [1, 10, 60] as const
export type Speed = (typeof SPEEDS)[number]
