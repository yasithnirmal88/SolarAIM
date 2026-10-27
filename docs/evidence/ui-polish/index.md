# Industrial console UI

Visual restyle of the SolarAIM frontend. Data loading, permissions, offline mode, and API calls are unchanged. Every number on screen comes from a field the app already loads.

## Screens

| Screen | Before | After |
| --- | --- | --- |
| Login | [before/login.png](before/login.png) | [after/login.png](after/login.png) |
| Overview | [before/overview.png](before/overview.png) | [after/overview.png](after/overview.png) |
| Heatmap | [before/heatmap.png](before/heatmap.png) | [after/heatmap.png](after/heatmap.png) |
| Alerts | [before/alerts.png](before/alerts.png) | [after/alerts.png](after/alerts.png) |
| Flags | [before/flags.png](before/flags.png) | [after/flags.png](after/flags.png) |
| Maintenance | [before/maintenance.png](before/maintenance.png) | [after/maintenance.png](after/maintenance.png) |
| System (Settings) | [before/system.png](before/system.png) | [after/system.png](after/system.png) |

Shots were taken in Chromium at 1440×900 against the Vite dev server, with Playwright routing `/api/v1/**` to fixture JSON. The helper is `frontend/ui-polish-shots.mjs`.

The signed-in user in the after shots is `chamika`, an administrator, on Vallibel Dolahena - Plant 1. The heatmap shot hovers the first high string so the latest-reading panel is filled.

## What the shell does

- Near-black header on every authenticated page: SolarAIM mark, centred links (Overview, Heatmap, Alerts, Flags, Maintenance, System), search, English, the signed-in name, and help.
- System is a menu. Settings and Ingestion stay visible to anyone who can open the console. Asset mappings still require `run_operations`. Users still requires `manage_users`. Log out stays in the account menu.
- Overview uses the dark hero from the dashboard mockup: current power, strings monitored, yield today, total yield, irradiance, ambient, wind, plus ring counts for strings in range and open alerts. Below that: today's hourly yield, the lowest deviation ratios, the day's active-power trend, the alert timeline, site conditions, and the existing last-cycle line.
- Heatmap uses the navy banner, status chips, per-inverter tiles (code, amps, ratio), and a sticky latest-reading panel.
- Alerts, Flags, Maintenance, Settings, Ingestion, Users, asset mappings, and the detail pages sit on the same light canvas and cards.
- Login is the same form on the dark console background.

## Tokens

Defined on `:root` in `frontend/src/styles/console.css`.

| Token | Use |
| --- | --- |
| `--aim-header` `#0b1220` | Top bar and login backdrop |
| `--aim-hero` `#0b2148` | Overview and heatmap banners |
| `--aim-canvas` `#f3f5f8` | Page background |
| `--aim-surface` `#ffffff` | Cards |
| `--aim-ink`, `--aim-muted`, `--aim-border` | Text and card edges |
| `--aim-green`, `--aim-amber`, `--aim-red`, `--aim-grey`, `--aim-slate` | Heatmap tiles |
| `--aim-severity-high/medium/low/info` | Alert severity |
| `--aim-font`, `--aim-pad-x`, `--aim-pad-y` | Type and page inset |

The header stacks and the content grids collapse at 980px, and the KPI grid goes to two columns at 720px.

## Left out

- The FusionSolar top menu and the left plant tree. SolarAIM already picks the plant in the header when more than one plant is loaded.
- Search and language switching. Both buttons open a short note. The search field is disabled. English is the only language.
- Month and Year on the yield chart were disabled when this evidence was written. They now read `GET /plants/{id}/daily-yield` (see [api.md](../../api.md)).
- A Critical / Major / Minor / Warning chip row. SolarAIM severities are high, medium, and low. Those counts are the open-alerts ring legend and the alerts page filters.
- The decorative grid–inverter–panel drawing. There is no diagram model to bind it to.
- A megawatt-hour conversion for total yield. The existing formatter prints kilowatt-hours, so 10390 is shown as 10,390 kWh.
- Help content beyond one paragraph about the pages already in the console.

Module temperature is shown. It is `module_temp_c` on the environment readings the overview already fetches.

## Checks

- `npm test`: 20 files, 100 tests, all passed.
- `npm run lint`: oxlint completed. Remaining warnings are the pre-existing effect and purity notices in providers, connectivity, and the reading queries.
- `npm run build`: `tsc -b` and the Vite production build succeeded.
- `npm run e2e` was not run. This environment has no Postgres, no `uv`, and no Docker, so the test-mode API (`APP_ENV=test`, `SOURCE_ADAPTER=fake`, `SCHEDULER_ENABLED=false`) could not be started.
