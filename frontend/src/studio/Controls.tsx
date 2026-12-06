import { useEffect } from 'react'
import { SPEEDS } from './scenarios'
import type { Speed } from './scenarios'
import { useStudio, useStudioStore } from './context'

export function Controls() {
  const st = useStudioStore()
  const { run, busy, playing, speed, error } = useStudio((s) => s)
  const finished = !!run && run.snapshot.tick >= run.scenario.steps

  // Playback = wall-clock rate of step requests (speed steps per second), not physics dt.
  useEffect(() => {
    if (!playing) return
    const id = setInterval(() => {
      const s = st.getState()
      if (!s.run) return
      const left = s.run.scenario.steps - s.run.snapshot.tick
      if (left <= 0) return s.setPlaying(false)
      if (s.busy) return // previous request still in flight: never send a stale expected_tick
      void s.step(Math.min(s.speed, left))
    }, 1000)
    return () => clearInterval(id)
  }, [playing, st])

  return (
    <section aria-label="Simulation controls" data-testid="sim-controls">
      <div className="toolbar">
        <button type="button" data-testid="play" aria-label={playing ? 'Pause' : 'Start'} disabled={!run || finished} onClick={() => st.getState().setPlaying(!playing)}>{playing ? 'Pause' : 'Start'}</button>
        <button type="button" data-testid="step" aria-label="Step" disabled={!run || busy || playing || finished} onClick={() => void st.getState().step(1)}>Step</button>
        <button type="button" data-testid="reset" aria-label="Reset" disabled={!run || busy || playing} onClick={() => void st.getState().reset()}>Reset</button>
        <label>Speed
          <select data-testid="speed-select" value={speed} onChange={(e) => st.getState().setSpeed(Number(e.target.value) as Speed)}>
            {SPEEDS.map((v) => <option key={v} value={v}>{v}x</option>)}
          </select>
        </label>
        <span data-testid="tick">Tick {run?.snapshot.tick ?? '-'} / {run?.scenario.steps ?? '-'}</span>
        <span data-testid="time-utc">{run ? `${run.snapshot.timestamp_utc} UTC` : ''}</span>
        {busy && <span role="status">Working...</span>}
      </div>
      <p className="note">Speed is the wall-clock rate of step requests (steps per second); simulation dt stays 15 min.</p>
      {error && (
        <div role="alert" data-testid="error">
          <strong>{error.code}</strong> (HTTP {error.status}): {error.message}{' '}
          <button type="button" aria-label="Dismiss error" onClick={() => st.getState().clearError()}>Dismiss</button>
        </div>
      )}
    </section>
  )
}
