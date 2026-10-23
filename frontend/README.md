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

Phase 10 replaces `canEditConfiguration` and the body of `useCan` in `src/features/auth/permissions.ts`. Settings edits stay limited to username `master` until that replacement. `useCan` returns true for any signed-in user. The permission names passed today are `acknowledge_alerts`, `resolve_alerts`, `manage_maintenance`, `toggle_monitored`, `edit_configuration`, and `run_operations`.

Phase 11 adds runtime API caching in the marked comment in `vite.config.ts`, and a query persister. Query keys are already stable arrays. Do not cache `/api/v1`. The service worker precaches the app shell only. `runtimeCaching` in `pwa.ts` is empty.

Phase 8 does not change the UI.

`POST /api/v1/operations/demo-scenario` exists only when `APP_ENV=test`. In any other environment the path is not registered. It is not in `docs/openapi.json`. Playwright uses it to seed one flag and one open alert. A second call returns the same ids and does not open a second alert.
