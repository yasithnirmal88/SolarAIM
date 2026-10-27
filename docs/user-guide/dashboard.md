# Dashboard

The operator dashboard is the Vite app in `frontend/`. It talks only to the SolarAIM API. Start the API with the steps in `backend/README.md`, then from `frontend/`:

```text
npm install
npm run dev
```

Open `http://localhost:5173/login`. The dev server uses port 5173. The API origin is `VITE_API_BASE_URL`, default `http://127.0.0.1:8000`.

## Sign in

The username is `master`. The password is the value of `SEED_MASTER_PASSWORD` from the seed command, the same account described in [api-and-auth.md](api-and-auth.md).

![Sign in](../evidence/phase-07/login.png)

A successful sign-in opens the overview. The token stays in this browser tab. **Log out** calls `POST /api/v1/auth/logout` and then drops the token in the tab. The server leaves the token valid until `expires_at`. Closing the tab ends the sign-in as well. There is no refresh token.

A failed sign-in shows the API message. An unknown username and a wrong password both come back as unauthenticated.

## Roles

The signed-in role comes from `GET /api/v1/auth/me`. The screen hides a button the role cannot use. A 403 from the API still shows a red toast, except when the account must change a temporary password. That case replaces the page with the change-password form and does not toast.

| Role | What the dashboard shows |
|---|---|
| Viewer | Read-only. No acknowledge, resolve, maintenance actions, monitored switch, Save, test notification, run cycle, rebuild, asset mappings, or Users. |
| Operator | Viewer, plus acknowledge, resolve, maintenance tasks, and the monitored switch. |
| Administrator | Operator, plus settings edits, ingestion actions, asset mappings, and Users. |

`master` is an Administrator. **Users** lists accounts and can create one, change its role or active flag, opt it into alert email, and set a temporary password. The person signs in with that password and is asked to choose a new one before the rest of the app. A role change applies the next time they sign in. The token already in this browser keeps its old role until it expires. Sign out and sign in again after your own role changes.

Log out stays available for every role, including during a forced password change.

## A flag and an alert

A flag and a confirmed alert stay distinct on every screen that shows either.

A flag is one abnormal cycle on a string. The badge is an outline labelled **Flag**. An alert is a row in the alerts list. Its badge is filled, and the colour follows the severity (`high`, `medium`, or `low`). A recovered time adds the word **Recovered**. The row is still an alert until it is resolved. Resolved alerts are not shown as badges on the heatmap.

The flags screen, and the flag badge tooltip, use this sentence:

> A flag becomes an alert only if the same fingerprint is seen again on the next consecutive cycle. A normal or ineligible cycle clears it. Missing, stale, or invalid readings never confirm it.

Flags are not notified.

## Screens

Times on screen use the plant timezone from the plant record. On the seeded plant that is `Asia/Colombo`.

The signed-in screens use a black top bar. Plant detail, the latest string readings, plant power, flags, alerts, cycles, and source health refresh every 30 seconds. Settings do not. The string chart, the overview irradiance hour, the yield-today chart, and the 24-hour alert list refresh on that same interval while their window ends at the current time. A window that ends on an older stored instant does not keep refreshing.

| Path | Screen |
|---|---|
| `/login` | Sign in, outside the shell |
| `/` | Overview |
| `/inverters` | Inverter heatmap |
| `/strings/:stringId` | String detail |
| `/flags` | Flags |
| `/alerts` | Alert list |
| `/alerts/:alertId` | Alert detail |
| `/maintenance` | Maintenance list and create form |
| `/settings` | Detection, baseline, and ingestion settings |
| `/ingestion` | Ingestion health |
| `/asset-mappings` | Asset mappings. The link is shown for `run_operations` |
| `/users` | Users. The link is shown for `manage_users` |

### Overview

The page opens with the plant name on a dark summary band. That band shows current power, yield today, total yield, irradiance, ambient temperature, module temperature, and wind from the latest environment point in the anchored hour. Power is the latest stored plant reading, in kW, or the text **No plant reading**. Irradiance is that point, or **No environment**, with a short line of the hour beside the number. A word next to irradiance names the light: **Bright** at 600 W/m² and above, **Moderate** from 200, and **Low light** below that.

A green ring counts strings whose latest ratio is within range. Under it, strings still show monitored count / string count. An orange ring counts open alerts. High, medium, and low stay as separate counts. Flags stay a separate count on that ring. Last cycle stays on the page as a status chip and the window.

**Yield today** is a bar chart for the plant-local calendar day that contains the anchor. Each bar is the change in `daily_yield_kwh` between readings in that hour and the previous hour. The first stored reading of the day is the starting point. When stored readings start late in the day, for example at 10:00, the yield produced before then is not put into the 10:00 bar. A note under the chart gives that amount, and the **Yield today** figure in the summary band still includes it. An empty day says **No yield readings for this day**. **Month** shows one bar per day of the anchor's month, and **Year** shows one bar per month, the sum of that month's days. Both read `GET /plants/{id}/daily-yield`. A day with no stored readings is an empty bar.

**Energy trend** plots the plant's active power in kW from the SmartLogger or plant reading, not a sum of strings. The time axis always runs 00:00 to 24:00 for the plant-local day, so a day with readings only from 10:00 to 11:05 shows a short line, not a stretched one.

**String ranking** lists the five lowest ratios of actual to expected current in the latest cycle. A label such as **INV-01 PV05** is the inverter number and the PV input. Hover it for the full string code. The card uses the same gates as detection: only monitored strings, only readings from the newest cycle within the stale tolerance, an expected current above `zero_current_a`, and site irradiance at or above `eval_min_irradiance_w_m2`. Below that irradiance, at night or at dawn, the card says strings are ranked in daylight only, instead of listing every string at 0.00.

**Site conditions** repeat irradiance, ambient temperature, and wind.

When the latest plant reading is inside the last hour, irradiance still ends at the current time. When that reading is older, the hour ends on the reading. The 24-hour alert list uses that same instant, or the newest confirmed time on the loaded page when the plant reading has no time. If that instant is older than 24 hours, the list ends there. The page then says **Readings as of** and the plant time. A live plant stays on the current time. If the alert list is cut short, the page says the timeline is truncated. Each row shows the severity colour, the fingerprint, the string (for example **INV-01 PV12**), the status, and the time. Several rows with the same fingerprint and time are different strings confirmed in the same cycle.

![Overview](../evidence/phase-07/overview.png)

The capture on 23 October 2026 is Vallibel Dolahena - Plant 1: 252 strings, 214 monitored, 7 open alerts (0 high, 1 medium, 6 low), 0 flags, and a succeeded cycle for 29 September 2026, 11:00–11:10. Plant power is 2,659.75 kW at 11:05 that day. The picture was taken before the plant clock, so the last hour and the alert list were empty against the computer date. Those windows now end on 11:05 that day and the page says **Readings as of**.

### Heatmap

`/inverters` is one grid per inverter. The heading is the plant name, with the latest light, ambient temperature, wind, and irradiance beside it. A cell opens that string. Hovering a cell fills the **Latest reading** panel with current, expected current, voltage, irradiance, and the cell outcome.

A legend on the page names not monitored, no baseline, within range, low, and high. Low is a red that deepens as the ratio falls. The line under the heading still states the two ratios in use.

A string with `monitored` false is grey and reads **Not monitored**. It has no flag or alert badge. A monitored string with no deviation ratio reads **No baseline**. Otherwise the cell compares the latest deviation ratio with the live low and high ratios from detection settings. Until those settings load, the page uses 0.60 and 1.40. Below the low ratio the cell is red, and the red deepens as the ratio falls. Between the two ratios it is green. Above the high ratio it is amber. A monitored cell with a baseline shows the string code, the current in A, and the ratio to two decimals. Hover shows the expected current, voltage, quality, observed time, and the flag fingerprint when one is present. A missing voltage does not remove the cell. Each inverter has one tally line: in range, high, low, no baseline, and not monitored.

A flag badge and an alert badge can both sit on one cell.

![Heatmap](../evidence/phase-07/heatmap.png)

On this capture the thresholds are 0.60 and 1.40. Inverter 01 shows green cells inside that band, amber cells above 1.40 with an **Alert** badge, a light-blue **No baseline** cell, and **Alert Recovered** on `mdb1-inverter-01-pv01`.

### String detail

The chart range buttons are **6h**, **24h**, **3d**, and **7d**. The default is 24h. The range ends at the current time when the newest reading for that string, or the plant reading when the string has none, is inside the range. When that instant is older, the range ends on it and the page says **Readings as of** with the plant time.

Above the chart, the latest point in the loaded range shows current, expected current, ratio, voltage, irradiance, outcome, baseline level, and baseline confidence. The chart draws current as a solid line, expected current as a dashed line, and irradiance on a second axis labelled **W/m²**. The current axis is labelled **A**. Dots mark evaluations: green is normal, red is abnormal, and grey is ineligible. A table under the chart lists those same points: time, current, expected, irradiance, and outcome. An empty range says **No readings in this range**.

The page also has the monitored switch and the open alerts and maintenance tasks for this string. Turning monitoring off waits for the API. It does not update the switch early.

![String detail](../evidence/phase-07/string-detail.png)

`mdb1-inverter-01-pv01` (PV1) on inverter 01, with monitoring on. The picture was taken before the plant clock: the 24h window ended at the computer time, 23 October 2026, while the newest stored cycle was 29 September, so the chart was empty. That window now ends on the newest stored reading when the reading is older than the selected range, and the page says **Readings as of**. The open alert is `low_current`, severity medium, status open, recovered at 29 September 2026, 10:45. There is no maintenance task for the string.

### Flags

The table lists the string, fingerprint, cycle window, and consecutive count. The string name links to string detail. The explanation quoted above is on the page.

![Flags](../evidence/phase-07/flags.png)

This capture has no flag rows. The explanation is still on the page.

### Alerts

Filter by status (`open`, `acknowledged`, `resolved`) and severity (`high`, `medium`, `low`). The high, medium, and low counts above the filters set that severity select. The table stays. Open a row for the detail: first detected, confirmed, last seen, recovered, the evaluation timeline, and delivery status. Above the evaluation table, one line states that one abnormal cycle is a flag and the next consecutive cycle confirms the alert. The table includes actual current, expected current, ratio, irradiance, and outcome. Delivery status lists each recipient, the status (`pending`, `sent`, or `failed`), the attempt count, and the last error. A flag is never emailed. A later cycle that only refreshes the same alert does not send another message.

![Alert delivery](../evidence/phase-09/alert-detail.png)

The capture is the demo-scenario alert `low_current` at severity medium. One email to `phase9-evidence@example.com` is `sent` after one attempt. The address was delivered only to a local test inbox.

**Acknowledge** marks an open alert acknowledged. **Resolve** needs a resolution note. A blank note is not sent. **Create maintenance task** opens maintenance with that alert id. Acknowledge and resolve update the alert on screen immediately, and put the previous value back if the request fails, including a second acknowledge.

![Alerts](../evidence/phase-07/alerts.png)

Seven open alerts. Six are `high_current` at severity low, confirmed 29 September 2026, 11:05. `mdb1-inverter-01-pv01` is `low_current` at severity medium, status open, and recovered.

![Alert detail](../evidence/phase-07/alert-detail.png)

`mdb1-inverter-01-pv12`: first detected 29 September 2026, 10:55, confirmed and last seen 11:05, not recovered. The timeline has two `abnormal` / `high_current` rows, both evaluated 14 October 2026, 20:23. Acknowledge, the resolution note, Resolve, and Create maintenance task are on the page.

### Maintenance

Filter by `open`, `in_progress`, and `completed`. Create a task from an alert when the address has `alert_id`. Otherwise create it from an asset type and asset id. **Start** moves a task to in progress. **Complete** asks for a note. Completing a task does not resolve the alert.

![Maintenance](../evidence/phase-07/maintenance.png)

This capture has no tasks. The form is **Create from asset**.

### Settings

Detection, baseline, ingestion, and notifications. The numbers on the page come from the API. The help text under each known key quotes the provisional default. An account with `edit_configuration` gets an input and **Save** for each key. A Viewer or an Operator sees the same values as text, with no save control. A failed save shows the API message and leaves the previous value on screen.

### Email

`recipients` is a JSON array of email addresses. `min_severity` is `low`, `medium`, or `high`. A confirmed alert at that severity or above is emailed once, to each address in that list and to each active user who opted in and has an email. A repeated address is used once. `notify_recovery` can be saved as true or false. Recovery email is not sent. **Send test notification**, shown with `edit_configuration`, sends one test message to each recipient and does not add a delivery row.

The SMTP host, port, user, password, and from address are environment settings (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`). They are not on this page. `FRONTEND_BASE_URL` is the dashboard origin used in the alert link. `ALERTS_ENABLED=false` publishes no confirmed alert, so it sends no mail.

![Notification settings](../evidence/phase-09/settings.png)

Signed in as `master` against the test database. Recipients is a one-address JSON array, minimum severity is `low`, and recovery email is false. **Send test notification** is on the page. The test message in [received-email.png](../evidence/phase-09/received-email.png) is a confirmed-alert message captured by the local inbox, not a message sent to a real server.

![Settings](../evidence/phase-07/settings.png)

Signed in as `master`, so each key has Save. The help lines include default 15 for stale tolerance, 0.60 and 1.40 for the current ratios, 100 and 12 for the baseline bucket and minimum samples, and 30 A / 1500 V for the ingestion limits.

### Ingestion health

Recent cycles show status, window, received, stored, rejected, and the error summary. Succeeded, partial, and failed statuses are coloured. Beside those counts, a bar shows how much of the received set was stored. The numeric columns stay. A failed status stays on the page. Source health is reachable or unreachable, with the source time when the API sends one.

**Run cycle** takes a window start. The field is read in the plant timezone and sent with that offset. The page then shows the counts from the response. **Rebuild baselines** starts a rebuild. There is no separate sync-assets button.

![Ingestion health](../evidence/phase-07/ingestion.png)

Source health was reachable. The source time on this capture is 28 September 2026, 00:03, which is the mock clock after that process had just started. The cycle list runs from late August through the succeeded 10-minute windows on 29 September, including partial days whose error summary is `out_of_range`.

## Install and offline data

The app can be installed. The name is SolarAIM, and the display mode is standalone. **Install** appears in the shell when the browser offers to install the app, and it hides when the app is already installed. The captures above were taken in a browser session that did not offer install, so the button is not in those pictures.

The installed app keeps a copy of the application shell. After one signed-in session, it also keeps the last overview, heatmap, flags, alerts list, and maintenance list, plus the last ten string pages that were opened. Times on the offline banner use the plant timezone, the same way the other screens do.

When the browser is offline, an orange banner reads **Offline - showing data from HH:MM**. That time is the last successful response. Write actions stay on screen and are disabled, with the tooltip **Unavailable while offline**. Acknowledgements, maintenance edits, the monitored switch, settings, ingestion, asset-mapping confirm, and user administration do not queue and are not sent later. Coming back online clears the banner and loads the current data.

**Log out** deletes the saved plant data. Opening the app offline after that shows the sign-in page only. A different account does not see the previous account's saved pages. The cache is kept for 24 hours. Sign-in, account, and operations requests are not saved in the service worker. Offline writes, background sync, and push notifications are not part of this app.
