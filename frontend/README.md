# SolarAIM dashboard

Vite + React + TypeScript app for the plant operator. The app talks only to the SolarAIM REST API. It does not call `mock-fusionsolar`.

Node.js 24.20.0 was used for this app. The package manager is npm.

```bash
npm install
npm run dev
npm test
npm run build
npm run lint
npm run e2e
```

`npm run dev` listens on port 5173 (`strictPort`). The API base URL is `VITE_API_BASE_URL`, default `http://127.0.0.1:8000`. The app calls that origin directly. `credentials` stays `omit`.

`npm test` is Vitest. `npm run e2e` is the Playwright suite. It runs once both processes are up: the API with `APP_ENV=test`, `SOURCE_ADAPTER=fake`, and `SCHEDULER_ENABLED=false`, and this dev server. Playwright does not start `mock-fusionsolar`. The operator spec reads the master password from `SEED_MASTER_PASSWORD` and fails with `SEED_MASTER_PASSWORD is required` when that variable is missing. Do not put the password in the spec.

The operator guide is `docs/user-guide/dashboard.md`. Library choices are [ADR-0007](../docs/adr/ADR-0007-frontend-stack-and-libraries.md).

## Handoff

`useCan` and `canEditConfiguration` read `permissions` from `GET /api/v1/auth/me`. They do not grant access from the username. Buttons the role lacks are not rendered. Asset mappings and Users are omitted from the nav unless the role has `run_operations` or `manage_users`. A 403 shows one red toast in the API client, except message `password_change_required`, which opens the change-password screen and keeps the session.

Phase 11 caches authenticated `GET /api/v1` responses in the service worker (`runtimeCaching` in `pwa.ts`, stale-while-revalidate, 24 hours). The cache key includes the token `sub`. `/api/v1/auth/*` and `/api/v1/operations/*` are not cached, and neither are non-GET requests. The signed-in query cache is in IndexedDB under `solaraim.query.{sub}`: overview, the latest heatmap, flags, the alerts list, the maintenance list, and the last 10 string pages. Logout deletes both caches. Offline mode disables write actions (acknowledge, resolve, maintenance, the monitored switch, settings Save, test notification, run cycle, rebuild, asset-mapping confirm, and user administration) and shows `Offline - showing data from HH:MM`. Key the cache on `sub`, not on the role alone, because a role change does not replace the token until the next sign-in.

Phase 8 does not change the UI.

`POST /api/v1/operations/demo-scenario` exists only when `APP_ENV=test`. In any other environment the path is not registered. It is not in `docs/openapi.json`. Playwright uses it to seed one flag and one open alert. A second call returns the same ids and does not open a second alert.
