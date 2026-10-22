# SolarAIM dashboard

Vite + React + TypeScript shell for the plant operator UI. The app talks only to the SolarAIM REST API.

Node.js 24.20.0 was used to scaffold this app.

```bash
npm install
npm run dev
npm test
npm run build
npm run lint
```

`npm run dev` listens on port 5173 (`strictPort`). The API base URL is `VITE_API_BASE_URL`, default `http://127.0.0.1:8000`.
