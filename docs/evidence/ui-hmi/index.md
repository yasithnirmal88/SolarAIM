# Grey HMI redesign: after screenshots

Branch `feat/ui-hmi`. Taken at 1366×768 (plain file) and full page (`-full`) against the local dev stack
(backend :8000, mock :8001, vite :5173) as a local Administrator account. No console errors or HTTP ≥ 400
on any page; a Viewer spot check (overview, heatmap, alerts, maintenance) was also clean.

| Page | Viewport | Full page |
| --- | --- | --- |
| Login | [login.png](login.png) | [login-full.png](login-full.png) |
| Overview | [overview.png](overview.png) | [overview-full.png](overview-full.png) |
| Heatmap | [heatmap.png](heatmap.png) | [heatmap-full.png](heatmap-full.png) |
| Alerts | [alerts.png](alerts.png) | [alerts-full.png](alerts-full.png) |
| Alert detail | [alert-detail.png](alert-detail.png) | [alert-detail-full.png](alert-detail-full.png) |
| Flags | [flags.png](flags.png) | [flags-full.png](flags-full.png) |
| Maintenance | [maintenance.png](maintenance.png) | [maintenance-full.png](maintenance-full.png) |
| Maintenance, New task drawer | [maintenance-drawer.png](maintenance-drawer.png) | [maintenance-drawer-full.png](maintenance-drawer-full.png) |
| System / Users | [users.png](users.png) | [users-full.png](users-full.png) |
| System / Settings | [settings.png](settings.png) | [settings-full.png](settings-full.png) |
| System / Ingestion | [ingestion.png](ingestion.png) | [ingestion-full.png](ingestion-full.png) |

The dev database has 2 inverters × 28 strings, all without a baseline in the evening, so the heatmap
shows hatched cells; the matrix uses 22 × 18 px cells, so 9 × 28 strings fit in the same panel at 1366×768.
