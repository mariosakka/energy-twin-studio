# Known issues

| Issue | Impact | Severity | Status | Workaround / next step |
|---|---|---|---|---|
| Repo lives in Google Drive; Drive writes `desktop.ini` into `.git/` | git maintenance fails (`bad object refs/desktop.ini`) | medium | open | `find .git -name desktop.ini -delete`; move repo to a local folder |
| 3D scene never rendered in a real browser (jsdom has no WebGL) | orbit, raycast clicks, interpolation unverified | medium | open | manual GPU smoke before demo; run `frontend/e2e/` after `npx playwright install` |
| PMV library vs Lab 2: 1.712 vs 1.767 (PPD 62.4 vs 65.3 %) | inside spec tolerance, PPD margin tight (2.9 of 3 pp) | low | accepted | documented method difference; optional course-algorithm implementation |
| ISO 7730 domain (air temperature 10–30 °C, abs(PMV) ≤ 2) | hot summer states become `invalid_comfort_person_hours`, not violations | low | accepted | report invalid hours alongside violations |
| Frontend bundle 2.3 MB single chunk (full ECharts import) | slower first load | low | open | code-split / import ECharts modules selectively |
| CI never executed (no remote yet); Python 3.11 untested locally (3.14 used) | version-specific breakage possible | medium | open | push to GitHub and confirm the first run |
