import { describe, expect, it } from 'vitest'
import schema from '../../contracts/scenario.schema.json'
import snapshot from '../../fixtures/snapshot.json'
import summer from '../../fixtures/summer.json'
import winter from '../../fixtures/winter.json'
import summerFault from '../../fixtures/summer_fault.json'
import type { Scenario, Snapshot } from '../src/generated/contracts'

// Type-level parity: JSON fixtures must be assignable to the TS types (checked by tsc via typecheck).
const snap: Snapshot = snapshot as Snapshot
const scenarios: Record<string, Scenario> = {
  summer: summer as Scenario,
  winter: winter as Scenario,
  summer_fault: summerFault as Scenario,
}
const sorted = (a: string[]) => [...a].sort()

describe('contract parity', () => {
  it('snapshot has the expected top-level keys', () => {
    expect(sorted(Object.keys(snap))).toEqual(
      sorted(['schema_version', 'run_id', 'tick', 'timestamp_utc', 'zones', 'occupants', 'energy', 'decision', 'alerts']),
    )
  })

  const zoneSchema = schema.properties.zones.items
  for (const [name, sc] of Object.entries(scenarios)) {
    it(`${name}: top-level and zone keys match schema`, () => {
      expect(sorted(Object.keys(sc))).toEqual(sorted(schema.required))
      expect(sorted(Object.keys(sc))).toEqual(sorted(Object.keys(schema.properties)))
      for (const z of sc.zones) {
        expect(sorted(Object.keys(z))).toEqual(sorted(zoneSchema.required))
      }
    })
  }
})
