# Phase 11 checklist

Boxes are ticked only when a test or a file in this directory supports them. The phase file is `plans/phases/phase-11-pwa-offline.md`.

## Inherited inputs

- [x] Phase 7 PWA shell precaches the app shell. The runtime-cache hook is the comment in `frontend/vite.config.ts`. Before this phase, `runtimeCaching` in `frontend/pwa.ts` is empty.
- [x] Phase 7 query keys are stable arrays. Live queries poll every 30 seconds (`frontend/src/lib/liveQuery.ts`).
- [x] Phase 10 gates writes with `permissions` from `GET /api/v1/auth/me` (`useCan`). Buttons the role lacks are not rendered. A 403 toasts once. `password_change_required` opens the change-password form.
- [x] Per-user caches are keyed on the token `sub` (user id), not the role. ADR-0007 is the frontend stack. Offline writes, background sync, and push stay out of scope.

## Tasks

- [x] **1. Runtime caching.** Workbox stale-while-revalidate for `GET /api/v1/**`, 24-hour max age, keyed per user. Exclude `/auth/*` and `/operations/*`. Never cache non-GET. Test: Playwright `context.setOffline(true)` after a warm load shows the overview. Evidence: `frontend/src/app/pwa.test.ts`, `frontend-e2e.log`, `offline-overview.png`.
- [x] **2. Query persistence.** TanStack Query persister to IndexedDB, per-user key, hydration on start, budget (overview, latest heatmap, flags, alerts list, maintenance list, last 10 string details). Test: unit tests for budget pruning; e2e reload offline renders the cached alerts list. Evidence: `frontend/src/lib/persistenceBudget.test.ts`, `offline-alerts.png`, `frontend-e2e.log`.
- [x] **3. Connectivity UI.** `navigator.onLine` plus a failed-fetch heuristic. Banner `Offline - showing data from HH:MM` in the plant timezone. Write actions disabled with a tooltip. Test: component tests for both states. Evidence: `frontend/src/app/OfflineBanner.test.tsx`, `frontend/src/api/client.test.ts`, `offline-overview.png`.
- [x] **4. Reconnect.** Refetch active queries and clear the banner. Test: e2e toggle offline then online. Evidence: `frontend-e2e.log` (`a warm session opens offline with cached pages and no writes`).
- [x] **5. Security.** Clear caches and IndexedDB on logout and on `sub` change. Test: e2e logout then offline shows login only. Evidence: `offline-login-after-logout.png`, `frontend-e2e.log`.
- [x] **6. Docs.** User-guide section on offline behaviour and its limits. Evidence: `docs/user-guide/dashboard.md` section "Install and offline data".

## Acceptance

- [x] After one online session the app opens offline and shows overview, heatmap, flags, alerts, and maintenance with a stale banner. Evidence: `offline-overview.png`, `offline-heatmap.png`, `offline-flags.png`, `offline-alerts.png`, `offline-maintenance.png`.
- [x] No write action can be attempted offline. Evidence: `frontend-e2e.log` (Create task, Save, Run cycle, and Rebuild baselines disabled; no write requests).
- [x] Logging out removes cached data. Evidence: `offline-login-after-logout.png`.
- [x] Lighthouse PWA audit still passes. Evidence: `lighthouse-pwa.json` (Lighthouse 11.7.1, PWA score 1, `installable-manifest` score 1).

## Planned deviations

- The signed-in account (`['auth', 'me']`) is stored in the per-user query cache so write controls stay on screen and disabled. `GET /api/v1/auth/*` is not in the service-worker cache.
- The plant list is stored with the overview so the shell can resolve the plant and its timezone while offline.
- Detection settings are stored with the heatmap so cell colours do not fall back after a reload.
- The service worker stores other successful `GET /api/v1` responses for 24 hours, except `/auth/*` and `/operations/*`. The 10-string cap is enforced on the IndexedDB query cache. Logout deletes both.
- The Workbox cache key is a URL with a `solaraim_user` query parameter. Workbox turns the key into a `Request`, so a bare `url + subject` string is not stored.
- Settings treats a cached account as signed in when the account refetch fails. `/auth/me` is excluded from the service worker, so `isSuccess` would otherwise hide Save.
- Mutations are not persisted and are not replayed. Offline writes are out of scope.
- Offline e2e uses `vite preview` on `http://127.0.0.1:4173`. The API process is given `CORS_ORIGINS` that include that origin. `.env` is not edited.
- No backend change was required.
