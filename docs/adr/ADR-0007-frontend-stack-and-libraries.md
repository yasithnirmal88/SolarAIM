# ADR-0007: Frontend stack and libraries
Date: 2026-10-22   Status: accepted
## Context
Phase 7 is the operator dashboard. The fixed stack is Vite, React, and TypeScript, and the UI talks only to the SolarAIM REST API. The phase file leaves the component library and the time-series chart library open. Most screens are lists, forms, badges, and toasts. One screen charts a string over at most seven days. The heatmap is a grid of strings. Component tests read the DOM. The dev server stays on port 5173 so the existing CORS default matches.
## Decision
- Layout, tables, forms, badges, and toasts use Mantine 8.3.18: `@mantine/core`, `@mantine/hooks`, and `@mantine/notifications`. Lists use the Mantine `Table`. The scaffold does not depend on `@mantine/charts`, `@mantine/form`, `@mantine/dates`, or `mantine-datatable`.
- The string chart uses Recharts 3.10.1. That is the only chart. The heatmap is a CSS grid.
- Server state uses TanStack Query 5.104.5. There is one `QueryClient` in `frontend/src/app/providers.tsx`.
- Routing is React Router 7.18.4 in SPA mode (`BrowserRouter` in `frontend/src/app/router.tsx`).
- API types are generated with `openapi-typescript` into `frontend/src/api/schema.d.ts` from `docs/openapi.json`. The fetch wrapper is hand-written.
- Component tests use Vitest 5.0.5, Testing Library (`@testing-library/react` 16.3.3 and `@testing-library/jest-dom` 7.0.1), and MSW 2. End-to-end tests use Playwright.
- The package manager is npm. `frontend/package-lock.json` is committed.
- The dev server is port 5173 with `strictPort`. The API base URL is `VITE_API_BASE_URL`, default `http://127.0.0.1:8000`. The app calls that origin directly, with `credentials` left `omit`.
## Alternatives considered
- shadcn. Rejected: more assembly, and there is no need to own the component source.
- MUI. Rejected: heavier, and a data grid is not required.
- uPlot. Rejected: canvas is harder to assert in Testing Library, and a 7-day series is small.
- ECharts. Rejected: larger than this shell needs.
## Consequences
- Tables stay on the Mantine `Table`. Recharts is limited to the string chart.
- Phase 12, 2026-10-27: Recharts also draws the overview irradiance strip for the anchored hour. Plant power has no sparkline.
- 2026-10-27: Recharts draws the overview **Yield today** hourly bar chart from `GET /plants/{id}/plant-readings`.
- Phase 11 adds runtime API caching in the marked comment in `frontend/vite.config.ts`. `/api/v1` is not cached. The service worker precaches the app shell only.
- Phase 11, 2026-10-27: authenticated `GET /api/v1` responses, except `/auth/*` and `/operations/*`, are cached stale-while-revalidate for 24 hours. The cache key is the request URL plus the token `sub`. TanStack Query persists the signed-in screens in IndexedDB under `solaraim.query.{sub}`. Logout deletes both. Offline writes, background sync, and push are not implemented.
- `openapi-typescript` 7.13.0 declares a peer dependency on TypeScript `^5.x`. This app is TypeScript 6.0.3 from the Vite template. `npm install openapi-typescript` stopped with `ERESOLVE` on 2026-10-22, so the generator is not installed in this scaffold.
- MSW 2 and Playwright are the chosen test tools. They are installed with the tasks that use them.
## Evidence (links to tests, scripts, data tables)
- `frontend/package.json` and `frontend/package-lock.json` record Mantine 8.3.18, Recharts 3.10.1, TanStack Query 5.104.5, React Router 7.18.4, Vitest 5.0.5, and Testing Library React 16.3.3. The Vite template resolved to Vite 8.3.5 and TypeScript 6.0.3.
- `frontend/src/app/AppLayout.test.tsx` renders the shell and finds the nav labels.
- On 2026-10-22, from `frontend/`, `npm run build`, `npm run lint`, and `npm test` passed. Vitest ran 1 test.
