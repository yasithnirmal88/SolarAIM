# UI Phase 1: foundation and application shell

Branch `feat/ui-phase-1-foundation`. This pass changes visual tokens and the application shell only: the Mantine theme, `frontend/src/styles/console.css`, and the `theme-color` meta tag. Page content, routes, queries, permissions, event handlers, component boundaries, and dependencies are unchanged.

| Page | Shot |
| --- | --- |
| Overview, light, 1440×900 | [shell-light.png](shell-light.png) |
| Overview, dark, 1440×900, account menu open | [shell-dark.png](shell-dark.png) |
| Overview, light, 820×1080 | [shell-tablet-light.png](shell-tablet-light.png) |
| Overview, light, 390×844 | [shell-mobile-light.png](shell-mobile-light.png) |
| Heatmap, light, 1440×900 | [heatmap-light.png](heatmap-light.png) |
| Alerts, light, 1440×900 | [alerts-light.png](alerts-light.png) |
| System / Settings, light, 1440×900 | [settings-light.png](settings-light.png) |
| Login, light, 1440×900 | [login-light.png](login-light.png) |

## How the shots were taken

Chromium (Playwright 1.64.1) against the Vite dev server at 1440×900, 820×1080, and 390×844. The backend could not be started in this environment (`uv` is not installed and there is no `backend/.env`), so the harness routed every `http://127.0.0.1:8000/api/v1/**` request to fixture JSON with an Administrator session. The fixtures cover the plant list, plant detail, latest reading, cycles, alerts, inverters, strings, string snapshot, readings, environment, daily yield, performance, and detection/ingestion configuration.

The shots show the shell and the existing page content with fixture data. They are not evidence of backend behaviour.

## What changed

- Navy header (`#0b1c33`), teal identity (`#0f7c86` light, `#2bb5bf` dark), neutral light canvas and deep navy dark surfaces.
- 60 px header and 48 px context bar on desktop; 15 px body, 14 px tables and controls, 24–26 px page titles.
- Navigation reads as the primary workspace: 38 px pill links, teal-tinted active state with an underline, and the System menu grouped in the same row.
- Account menu, plant selector, search, install, and help actions share one 36–38 px control rhythm. The plant context bar carries the page title, plant, data time, last ingestion, and live state.
- Cards, tables, buttons, badges, inputs, dropdowns, tabs, tooltips, empty states, notices, and skeletons use the same radius, border, and spacing scale.
- Responsive layout keeps every monitoring label visible: the header wraps to two rows at 1180 px and three rows below 480 px; the context bar wraps instead of clipping; tables scroll inside their card; the page never scrolls horizontally (checked from 1440 px down to 320 px).

## Checks

- `npm run build`: `tsc -b` and the Vite production build passed.
- `npm run lint`: passed with the pre-existing oxlint warnings (effect/purity and fast-refresh notices) and no new findings.
- `npm test`: 180 of 181 tests passed. `src/features/overview/screens.test.tsx > renders the overview tile from fixture JSON` timed out at 5 s under full-suite load; the same file passed 17/17 when run alone. The flake also occurs on `main` and is not introduced by this change.
- Playwright run: no page errors and no console errors on Overview, Heatmap, Alerts, Settings, or Login. Document `scrollWidth` equalled the viewport at 1440, 1280, 1180, 1100, 1024, 960, 900, 820, 720, 480, 390, 360, and 320 px.
- `npm run e2e` was not run: it needs the test API (`APP_ENV=test`, `SOURCE_ADAPTER=fake`, `SCHEDULER_ENABLED=false`), which requires the missing backend environment.
