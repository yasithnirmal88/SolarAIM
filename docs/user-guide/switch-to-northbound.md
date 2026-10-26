# Switch to the Northbound adapter

The mock process stays installed. Switching is an environment change on the backend. Rollback is `SOURCE_ADAPTER=mock`.

Field mapping, login, errors, and call limits are in [ADR-0008](../adr/ADR-0008-northbound-adapter.md). Tests use recorded documentation examples. No live switch-over has been run, and no live confirmed alert has been recorded.

`SOURCE_ADAPTER`, `ALERTS_ENABLED`, `SCHEDULER_ENABLED`, and the `NORTHBOUND_*` variables are read from `backend/.env` when a process starts. The API must be restarted after a change. A CLI command starts a new process and reads the file itself. These four are not on the settings screen.

One API process should use the account. A second login invalidates the token the first process is using. The client does not log the token, the password, an `Authorization` header, or the raw credential.

## Credentials

In `backend/.env`, set the API account. Leave `SOURCE_ADAPTER=mock` for the dry-run.

| Variable | Role |
|---|---|
| `NORTHBOUND_BASE_URL` | Management-system origin, for example `https://xxx.fusionsolar.huawei.com` with the real host. No path and no user info. |
| `NORTHBOUND_USER_NAME` | API account name. The login field is `userName`. |
| `NORTHBOUND_SYSTEM_CODE` | API account password. The login field is `systemCode`. |

Do not commit real values. An empty `NORTHBOUND_BASE_URL` with `SOURCE_ADAPTER=northbound` fails the client with a contract error.

## Dry-run

From `backend/`, with the credentials set and `SOURCE_ADAPTER` still `mock`:

```text
uv run python -m app.cli sync-assets --source northbound --dry-run
```

`--source northbound` builds that client for this command only. The command writes nothing. A `proposed` line is an existing SolarAIM asset:

```text
proposed asset_type=<plant|inverter|string> asset_id=<uuid> source_key=northbound source_asset_id=<id> code=<existing code>
```

An `unmatched` line has no `asset_id`. The command does not create plants, inverters, or strings, and it does not change `monitored`, `code`, `name`, or the mock source columns.

The code compared with the catalog is the Northbound identifier: plant code, inverter SN or decimal id, or `{inverter id}:PV{n}`. Those values are not the seeded SolarAIM codes, so a match is one existing asset under that parent with the same name. Zero or several names stay unmatched.

A child is unmatched until its parent resolves. On the first dry-run that is usually the plant only. Confirm the plant, run the dry-run again, then the inverters, then the strings.

`sync-assets` for northbound without `--dry-run` exits 2 and prints `northbound sync-assets requires --dry-run`. `POST /api/v1/operations/sync-assets` while `SOURCE_ADAPTER=northbound` returns a validation error: northbound assets are confirmed through asset mappings.

## Confirm on the screen

Set `SOURCE_ADAPTER=northbound`. Leave `SCHEDULER_ENABLED=false` so the scheduler does not ingest before the mappings are confirmed. Restart the API.

The Asset mappings screen reads the configured adapter. Sign in and open **Asset mappings** (`/asset-mappings`). The page lists confirmed rows and proposals. Proposals are computed on that read and are not stored. Unmatched devices stay on the dry-run output. They are not on the screen.

Press **Confirm** on a proposal you accept. The button waits for the response. A success moves that row to **Confirmed** with a UTC time. A failure shows the API message. An unknown asset is 404 `not_found`. A source id that is already mapped, or an asset that already has `northbound`, is 409 `conflict`. The asset UUID and the mock `source_key` and `source_asset_id` stay as they are.

Refresh after each parent. Inverters appear after the plant is confirmed. Strings appear after that inverter is confirmed.

The route and the request body are in [docs/api.md](../api.md).

## Backfill

With `SOURCE_ADAPTER=northbound` and the mappings confirmed, from `backend/`:

```text
uv run python -m app.cli backfill --from <ISO-8601> --to <ISO-8601>
```

`--from` and `--to` are the history range. The range is half-open. A date with no offset is local midnight in the plant timezone (`Asia/Colombo` on the seeded plant). The end is capped at the latest completed cycle boundary in source time. The command prints one line per day. A day whose cycle already succeeded is skipped.

Historical Device Data allows at most three days and 10 devices of one type on one call. The adapter requests one day at a time and at most 10 devices per call, so a longer range stays inside that limit. No separate backfill command was added.

Stored readings use `source_key=northbound` on the mapped UUID. The mock columns on the asset stay as they are. `backfill` does not evaluate.

## Rebuild baselines

From `backend/`:

```text
uv run python -m app.cli rebuild-baselines
```

The command prints one line per plant: `version`, `window`, `samples_used`, `cells_written`, `coverage`, and `insufficient`.

The only comparison on record is the fixture run in ADR-0008. That run first printed `coverage=0/1`, `samples_used=0`, `cells_written=0`, and `insufficient=mdb1-inverter-01-pv01`. On 2026-10-27, after `Grid-connected` maps to `producing`, the same fixture prints `version=1`, `samples_used=1`, `cells_written=1`, and coverage still `0/1` with that string insufficient. The fixtures are documentation examples. The live comparison is still pending.

## Shadow, then alerts

Set `ALERTS_ENABLED=false` and restart the API. The default is `true`. For a provisional 24 hours, leave it `false`. That wait is a procedure. No job turns alerts back on.

While it is `false`, analysis still stores evaluations and confirmation states. It does not publish a confirmed alert, so no alert row is inserted. A flag stays confirmation state. Missing, stale, and invalid readings still never confirm. The two-cycle rule and the detection thresholds are unchanged.

`SCHEDULER_ENABLED=true` is what runs those cycles. Turn it on only after `ALERTS_ENABLED=false` is in effect, if you want the observation period to ingest. Restart after that change too.

After the 24 hours, set `ALERTS_ENABLED=true` and restart. The next pair of consecutive abnormal cycles can confirm an alert again.

No live shadow period has been run, and no live confirmed alert has been recorded. The gate is covered by `test_alerts_enabled_gates_the_confirmed_alert`.

## Rollback

Set `SOURCE_ADAPTER=mock` and restart the API. Leave `mock-fusionsolar` running and leave `SOURCE_BASE_URL` pointed at it. Confirmed `northbound` mapping rows can stay. Cycles use the mock columns again. The `NORTHBOUND_*` values can stay in `.env`. They are used when the adapter is `northbound`.
