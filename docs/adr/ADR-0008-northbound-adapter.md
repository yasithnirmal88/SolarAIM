# ADR-0008: Northbound adapter mapping
Date: 2026-10-23   Status: accepted
## Context
Phase 8 replaces the report-replay mock with live FusionSolar data through the same `ExternalSourceClient` interface. The adapter may use only an official Huawei document. The document now in the workspace is the SmartPVMS 25.2.0 NBI Reference, Issue 03, dated 2025-11-25, published by Huawei Digital Power Technologies Co., Ltd. The cover title is "SmartPVMS 25.2.0 NBI Reference". The PDF title property is "NBI Reference". The copy used for this mapping is `docs/knowledge/SmartPVMS 25.2.0 Northbound API Reference.pdf`. Section 2 says to take the latest issue from Company Management > Northbound Management > Developer Guide. This ADR records Issue 03.

The reference is the Northbound API of SmartPVMS, the management system FusionSolar plants report to. It is a JSON REST API over HTTPS. It is not a Smart Logger poll. Basic APIs return the plant list, the device list, real-time plant data, and 5-minute device data. String inverters (`devTypeId` 1) expose PV1–PV36 input current and voltage, active power, daily yield, internal temperature, and inverter state. Environmental monitoring instruments (`devTypeId` 10) expose irradiance, temperature, PV temperature, and wind speed. Those are the same quantities the inverter and EMI reports already feed into `StringReadingDTO`, `InverterReadingDTO`, `EnvironmentReadingDTO`, and `PlantReadingDTO`.

Section 3 defines two access modes. OAuth Connect is for a third-party enterprise platform, is described as trial use in Europe only, and needs an owner to authorize the app in a browser. Installer-built platforms use an API account, and Basic APIs are available in that mode. SolarAIM is the installer-built monitor for one plant. This phase does not control plant equipment, so the control APIs are unused. The adapter therefore uses the API account.

DTO shapes stay `SourceAsset`, `StringReadingDTO`, `InverterReadingDTO`, `EnvironmentReadingDTO`, `PlantReadingDTO`, and `SourceBatch` in `backend/app/sources/dto.py`. `source_key` for this adapter is `northbound`. Readings are timezone-aware UTC. The sample plant timezone remains `Asia/Colombo` on the plant row. Shadow mode is the `ALERTS_ENABLED` switch, recorded below. The string-level baseline comparison is recorded below.

## Decision
### Access mode and token
The adapter logs in with the API account. It does not call the OAuth authorize, token, or revoke URLs.

Login is `POST https://{management-system-domain}/thirdData/login`. The host is the domain name of the management system. Section 7.1's example form is `https://xxx.fusionsolar.huawei.com/thirdData/login`, with the real network-management host substituted. The body is JSON:

| Parameter | Role |
|---|---|
| `userName` | API account name. Mandatory. |
| `systemCode` | Password. Mandatory. The document names this parameter `systemCode`, not `password`. |

A successful login returns `success: true` and `failCode: 0`. The credential is the `XSRF-TOKEN` response header. Section 7.1 also calls that header `xsrf-token`. Later data requests send it back in the request header, with `Content-Type: application/json` and `Accept: application/json, */*`.

There is no refresh token in this mode. Section 3.2.2.1 says the token is valid for 30 minutes, may be reused until it expires, and must be obtained again by calling login after it expires. Each login generates a new token and invalidates the previous one. Section 7.1 adds that continuous use of a token within 30 minutes extends that validity, and that an account has one online session, so a repeated login invalidates the token already issued. The adapter reuses the current token. It calls login again only when it has no token, the token has expired, or a data call returns `failCode` 305. It does not log in on a fixed timer.

Task 2 fixtures under `backend/tests/fixtures/northbound/` copy the section 3.2.2.1 login example. They are a documentation example, not a live capture. The reference does not print that response's `XSRF-TOKEN` value (it is a figure), so the fixture header values are stripped placeholders. The `failCode` 305 fixture is the documented response packet with that code, not a live capture.

Logout is `POST https://{management-system-domain}/thirdData/logout` with body `xsrfToken`. It makes the token expire immediately. The adapter does not call it on a cycle. Login and logout each allow five calls per API account every 10 minutes. A sixth call in that window returns `failCode` 407. Five consecutive incorrect passwords within 10 minutes lock the account for 30 minutes.

OAuth Connect, recorded here so a later task does not invent it, is not used:

| Step | Documented call |
|---|---|
| Owner authorization | `GET https://oauth2.fusionsolar.huawei.com/rest/dp/uidm/oauth2/v1/authorize` |
| Authorization code | Valid for 5 minutes. Returned on the redirect URI. |
| Token | `POST https://oauth2.fusionsolar.huawei.com/rest/dp/uidm/oauth2/v1/token` with `Content-Type: application/x-www-form-urlencoded`. `grant_type=authorization_code` sends `client_id`, `code`, `redirect_uri`, `client_secret`. The response is `access_token`, `refresh_token`, `expires_in`, `scope`, and `token_type` fixed at `Bearer`. The access token is valid for 60 minutes. The documented example has `expires_in` 3600. |
| Refresh | The same token URL with `grant_type=refresh_token`, `refresh_token`, `client_id`, and `client_secret`. A refresh invalidates the previous access token even when that access token has not expired. The document does not state a refresh-token lifetime. |
| Data calls | `Authorization: Bearer {access_token}` on the same `/thirdData/` paths. |
| Revoke | `POST https://oauth2.fusionsolar.huawei.com/rest/dp/uidm/oauth2/v1/revoke-token` |

### Calls the adapter makes
All of these are `POST` under `https://{management-system-domain}`.

| Protocol method | Northbound API | Path |
|---|---|---|
| `fetch_assets` | Plant List | `/thirdData/stations` |
| `fetch_assets` | Device List | `/thirdData/getDevList` |
| `fetch_assets` | Real-Time Device Data, string and residential inverters only | `/thirdData/getDevRealKpi` |
| `fetch_readings`, `fetch_history` | Historical Device Data | `/thirdData/getDevHistoryKpi` |
| `fetch_readings` | Real-time Plant Data, for the plant yield snapshot | `/thirdData/getStationRealKpi` |
| `health` | No health path is documented | — |

`health` has no documented URL. A later task may treat a successful authenticated response that carries `params.currentTime` as `SourceHealth`, and must not add a path this reference does not name. `health` must not call login while a token is still valid.

Plant List request parameters are `pageNo` (mandatory) and optional `gridConnectedStartTime` and `gridConnectedEndTime` in milliseconds. The adapter sends `pageNo` only and follows `pageCount`. The response example returns `pageSize` 100. The request table does not include a `pageSize` parameter. At most 100 plants are queried at a time (`failCode` 20015).

Device List request parameter is `stationCodes`, a comma-separated list of `plantCode` values, at most 100 plants per call.

Historical Device Data request parameters are `devIds` or `sns` (one of them), `devTypeId`, `startTime`, and `endTime`. Times are milliseconds. `failCode` 20604 means `startTime` is later than or equal to `endTime`. `failCode` 30032 means the query segment is longer than three days. The description limits one call to 10 devices of one type across at most three days (`failCode` 30031). The document does not say whether `endTime` is inclusive. The adapter passes the SolarAIM window through as `startTime` and `endTime` and does not shift either end. `fetch_history` yields day-sized batches, which is inside the three-day maximum, and at most 10 devices per call.

Real-Time Device Data uses `devIds` or `sns`, and mandatory `devTypeId`. At most 100 devices of one type per call. The description says the minimum collection interval is 5 minutes.

Real-time Plant Data uses `stationCodes`, at most 100 plants per call. The description says the data is updated every 5 minutes. FAQ 8.4 says the API usually returns collected data in 5 minutes.

Supported `devTypeId` values for real-time and historical device data include 1 (string inverter), 10 (EMI), and 38 (residential inverter). SmartLogger is `devTypeId` 2 on the device list and is not a supported type on either KPI API. The adapter does not request it.

`fetch_readings` and `fetch_history` take string, inverter, and environment rows from Historical Device Data, because each row has `collectTime`. Real-Time Device Data has the same keys and no `collectTime`, so it is not the cycle source. It is used only while listing string assets. Plant yield comes from Real-time Plant Data, which also has no `collectTime`.

A response with `success: true` and `failCode` 0 is data. `params.currentTime` is the current system timestamp in milliseconds. Historical rows carry `collectTime`, the collection time in milliseconds. The documented example shows successive `collectTime` values 300000 milliseconds apart.

### Asset mapping
Northbound ids are stored as `source_asset_id`. SolarAIM UUIDs stay the primary keys. `code` has no Northbound field. The values below are documented identifiers placed in the required `code` field so asset matching can fall through to `name`. `monitored_hint` is always null. `extra` holds documented strings the DTO has no other place for.

| Kind | `source_asset_id` | `parent_source_asset_id` | `name` | `code` | `extra` |
|---|---|---|---|---|---|
| `plant` | `plantCode` | null | `plantName` | `plantCode` | `capacity` (kWp), `gridConnectionDate`, `plantAddress` when present |
| `inverter` | decimal `id` from the device list | `stationCode` | `devName` | `esnCode` when present, otherwise the decimal `id` | `devDn`, `esnCode`, `invType`, `model`, `devTypeId`, `softwareVersion` |
| `string` | `{inverter id}:PV{n}` | decimal inverter `id` | `PV{n}` | `{inverter id}:PV{n}` | `devTypeId` of the parent inverter |

`{inverter id}:PV{n}` is a SolarAIM identity composed from the documented device `id` and the documented PV index. The device list has no string device.

Inverters are `devTypeId` 1 and `devTypeId` 38 only. String index `n` is 1..36 on a string inverter and 1..8 on a residential inverter, matching the PV keys in the real-time device data list. A string asset is emitted for index `n` when the real-time `dataItemMap` for that inverter contains `pv{n}_i` or `pv{n}_u` with a non-null value. A null or absent key on that snapshot does not create a string. A numeric zero does. `fetch_assets` learns this from one Real-Time Device Data call per inverter type. An input that is null at that moment and has a value later is absent until a later asset fetch sees it.

EMI (`devTypeId` 10) is not an asset. Its rows become environment readings on the plant. When a plant has one EMI, that device is the source. When a plant has more than one EMI, the DTO has no instrument id, so the adapter raises `SourceContractError` rather than writing two rows onto the same plant and timestamp. Other device types, including SmartLogger, grid meter, battery, and optimizer, are not assets and are not read for KPI.

### Reading mapping
`observed_at` for device rows is `collectTime` converted from epoch milliseconds to timezone-aware UTC. `observed_at` for a plant row is `params.currentTime` of the Real-time Plant Data response, the same conversion. The plant row is included in `fetch_readings` when that timestamp falls inside `[window_start, window_end)`. Historical batches leave `plant` empty. The plant API is a snapshot, and the hourly, daily, monthly, and yearly report APIs are delayed energy reports (FAQ 8.5), not a 5-minute power series.

Documented return types are Double unless noted. Examples sometimes serialize those numbers as JSON strings. Null in `dataItemMap` stays null. `quality` stays `ok`. `source_record_id` stays null. The reference does not define a record id or a clamped or estimated quality.

String readings, from the parent inverter's `dataItemMap`. One DTO per index that has a non-null `pv{n}_i` or a non-null `pv{n}_u` on that sample.

| Northbound field | Unit | DTO field |
|---|---|---|
| parent device `devId` and index `n` | — | `source_asset_id` = `{devId}:PV{n}` |
| `collectTime` | ms | `observed_at` |
| `pv{n}_i` | A | `current_a` |
| `pv{n}_u` | V | `voltage_v` |

`n` is 1..36 for `devTypeId` 1 and 1..8 for `devTypeId` 38. Keys for both real-time (section 5.1.2.2) and historical (section 5.1.2.3) data use those names.

Inverter readings, `devTypeId` 1 and 38.

| Northbound field | Unit | DTO field |
|---|---|---|
| `devId` | — | `source_asset_id` (decimal) |
| `collectTime` | ms | `observed_at` |
| `active_power` | kW | `active_power_kw` |
| `inverter_state` | none | `status_text`, via the table below |
| `day_cap` | kWh | `daily_energy_kwh` |
| `temperature` | °C | `internal_temp_c` |

`inverter_state` is a Double in the data list. `status_text` is the description in Table 5-1 (real-time) and Table 5-2 (historical). The two tables list the same values. A value that is not in the table is stored as its decimal digits, with no added label.

| Value | `status_text` |
|---|---|
| 0 | Standby: initializing |
| 1 | Standby: insulation resistance detecting |
| 2 | Standby: irradiation detecting |
| 3 | Standby: grid detecting |
| 256 | Start |
| 512 | Grid-connected |
| 513 | Grid-connected: power limited |
| 514 | Grid-connected: self-derating |
| 768 | Shutdown: on fault |
| 769 | Shutdown: on command |
| 770 | Shutdown: OVGR |
| 771 | Shutdown: communication interrupted |
| 772 | Shutdown: power limited |
| 773 | Shutdown: manual startup required |
| 774 | Shutdown: DC switch disconnected |
| 1025 | Grid scheduling: cosψ-P curve |
| 1026 | Grid scheduling: Q-U curve |
| 1280 | Ready for terminal test |
| 1281 | Terminal testing... |
| 1536 | Inspection in progress |
| 1792 | AFCI self-check |
| 2048 | I-V scanning |
| 2304 | DC input detection |
| 40960 | Standby: no irradiation |
| 45056 | Communication interrupted (written by SmartLogger) |
| 49152 | Loading... (written by SmartLogger) |

`run_state` (0 disconnected, 1 connected) is not `status_text` and has no inverter DTO field.

Environment readings, `devTypeId` 10. The same keys exist on the real-time and historical lists. `plant_source_asset_id` is the EMI device's `stationCode`.

| Northbound field | Unit | DTO field |
|---|---|---|
| EMI `stationCode` | — | `plant_source_asset_id` |
| `collectTime` | ms | `observed_at` |
| `radiant_line` | W/m2 | `irradiance_w_m2` |
| `temperature` | °C | `ambient_temp_c` |
| `pv_temperature` | °C | `module_temp_c` |
| `wind_speed` | m/s | `wind_speed_ms` |

The EMI key is `temperature`, described as "Temperature". The DTO name `ambient_temp_c` is the source-neutral field it fills. `pv_temperature` is the separate module temperature.

Plant power, from Real-time Plant Data (`/thirdData/getStationRealKpi`).

| Northbound field | Unit | DTO field |
|---|---|---|
| `stationCode` | — | `source_asset_id` |
| `params.currentTime` | ms | `observed_at` |
| `day_power` | kWh | `daily_yield_kwh` |
| `total_power` | kWh | `total_yield_kwh` |
| — | — | `active_power_kw` is null |

The real-time plant data list has no active-power key. `total_power` is total yield in kWh, not kilowatts. Grid-meter `active_power` is in W on `devTypeId` 17 and is not plant power.

### Fields the DTO does not carry
These are present in the reference and are not mapped. The DTO is not extended. Detection and the current DTOs do not need them, and a new field would have to stay source-neutral and optional for the mock and fake adapters.

| Northbound field | Why it is left off |
|---|---|
| Plant `real_health_state` (1 disconnected, 2 faulty, 3 healthy), `month_power`, `day_income`, `total_income`, `day_on_grid_energy`, `day_use_energy` | No plant DTO field. `active_power_kw` stays null rather than being filled from a yield or revenue key. |
| Inverter phase voltages and currents, `efficiency`, `power_factor`, `elec_freq`, `reactive_power`, `mppt_power`, `total_cap`, `open_time`, `close_time`, `mppt_total_cap`, `mppt_1_cap`..`mppt_10_cap`, `run_state` | The report contract already ignores this set in core. |
| EMI `wind_direction` (Degree), `radiant_total` (daily irradiation, MJ/m2) | No environment DTO field. The unit of `radiant_total` is MJ/m2, not kWh/m2. |
| EMI `horiz_radiant_line`, `horiz_radiant_total` | The reference marks both invalid, default null. |
| Plant timezone | The plant list has no timezone field. `gridConnectionDate` carries an offset and is not the plant timezone. Epoch milliseconds are already absolute. Section 6.3 is a timezone-code table and is not returned on these APIs. |
| String `monitored` | No such field. `monitored_hint` stays null. |

### Errors
A body with `success: false` carries integer `failCode`. `failCode` 0 is the normal status. HTTP 200 means the API was called, including a login whose body then says `failCode` 0 or a failure code. Section 7.1 states that for login.

`SourceUnavailableError` is the retryable class. `SourceContractError` is not retryable. Login `failCode` 20400 is `SourceContractError` even though its causes include lockout and the session limit, because its causes also include a wrong account name, wrong password, or wrong parameter name, and another login attempt counts toward the five-failure lock.

`SourceUnavailableError`:

| Code | Where it is documented | Description |
|---|---|---|
| 20004 | 6.1 | The server is abnormal. |
| 305 | 6.1 | You are not online and need to log in again. The adapter logs in once and retries the data call. |
| 407 | 6.1 and section 4 | The API access frequency is too high. Section 4 says to lower the call frequency. |
| 429 | section 4, not listed in 6.1 | System-level flow control. Wait 1 minute and try again. If it persists, wait longer. |
| 20200 | 6.1 | The system is busy. Try again later. |
| 20614 | 6.1 | The network communication is abnormal. |
| 20618 | 6.1 | The number of API calls has reached the maximum for this API account for the day. |
| 20626 | 6.1 | Failed to bind the plant due to an internal error. |
| 30008 | 6.1 | Failed to call the internal API. |
| HTTP 500 | 6.4 | System error. |
| HTTP 5xx | section 2.2 | Server error while processing the request. |

`SourceContractError` for every other `failCode` in section 6.1:

| Code | Description |
|---|---|
| 20001 | The unique code of the PV module library configuration is empty. |
| 20002 | The API account has been disabled. |
| 20003 | The API account has expired. |
| 20005 | The device ID, SN, or DN cannot be empty. |
| 20006 | Some devices do not match the device type. |
| 20007 | The system does not have the desired power plant resources. |
| 20008 | The value of `devTypeId` cannot be empty. |
| 20010 | The plant list cannot be empty. |
| 20011 | The device list cannot be empty. |
| 20012 | The query time cannot be empty. |
| 20013 | The device type is incorrect. The API does not support operations on some devices. |
| 20015 | A maximum of 100 plants can be queried at a time. |
| 20016 | A maximum of 100 devices can be queried at a time. |
| 20017 | A maximum of 100 devices can be queried at a time. |
| 20019 | The switch type is incorrect. |
| 401 | You do not have the related data API permission. |
| 20028 | The system does not have related user information. |
| 20029 | Invalid user information. |
| 20030 | Failed to create the I-V curve diagnosis task. |
| 20034 | The task does not exist. |
| 20038 | The authorization code list is empty or out of range [0, 1000]. |
| 20039 | The DOD value is out of range [0, 100]. |
| 20040 | The charge/discharge switch parameter value is invalid. |
| 20041 | The control type cannot be empty for forced charge and discharge. |
| 20042 | The target SOC for charge/discharge is empty or invalid. |
| 20043 | The charge/discharge duration is empty or invalid. |
| 20044 | The unique ID of a charge/discharge task cannot be empty. |
| 20045 | Unauthorized PV plants exist in the input parameters. |
| 20046 | Unauthorized devices exist in the input parameters. |
| 20047 | The forced charge/discharge power is invalid. |
| 20048 | Duplicate charge and discharge task ID. |
| 20049 | Failed to deliver the charging and discharging task. |
| 20050 | The charging and discharging task query parameter does not exist. |
| 20051 | Failed to set the battery DOD. |
| 20055 | The plant list and device list parameters cannot be empty at the same time. |
| 20056 | Resources that are not authorized by the owner exist. |
| 20116 | The inverter control parameter is incorrect. |
| 20117 | The plant DN is invalid or the control type is not supported. |
| 20400 | The API account name or password is incorrect, the parameter name is incorrect, the API account is locked, the password has expired, or the number of online sessions reaches the upper limit. |
| 20604 | `startTime` is later than or equal to `endTime`. |
| 20605 | The time parameter contains a negative value. |
| 20606 | When only the start time is entered, it is later than or equal to the current time. |
| 20607 | The task list is empty. |
| 20608 | Duplicate plant IDs exist in the input parameters. |
| 20609 | The plant networking is abnormal. |
| 20610 | The plant does not support default configuration. |
| 20611 | Input parameter values exceed the valid range. |
| 20612 | An input parameter is empty. |
| 20613 | The default setting task fails to be sent for all plants. |
| 20615 | The same task is being executed in the current plant. |
| 20616 | The task ID is empty. |
| 20617 | The query result of the default plant setting task is empty. |
| 20619 | The number of task IDs exceeds 100. |
| 20620 | The task ID does not exist. |
| 20621 | The resource is not authorized by the owner. |
| 20622 | The plant DN is invalid or the account does not have permission on the plant. |
| 20623 | The plant DN does not belong to the company or subsidiary of the owner. |
| 20624 | The owner has been bound to the plant. |
| 20625 | Binding a plant whose sharing request has been accepted by the owner is not allowed. |
| 20627 | Third-party dispatch mode has never been set for the plant. |
| 20628 | The battery working mode is not `thirdPartyDispatch`. |
| 20629 | The device in the plant does not support the current setting or query. |
| 20631 | The device does not exist in the plant. |
| 21000 | The basic information for plant creation is empty. |
| 21001 | The plant name is empty or in an incorrect format. |
| 21002 | The plant type is empty or incorrect. |
| 21003 | The grid connection time must be a positive number. |
| 21004 | The format of the contact name is incorrect. |
| 21005 | The format of the contact information is incorrect. |
| 21006 | The C&I plant and utility plant cannot be EV-charger-only plants. |
| 21007 | The grid connection time cannot be set for an EV-charger-only plant. |
| 21008 | The string capacity cannot be set for an EV-charger-only plant. |
| 21009 | The electricity price cannot be set for an EV-charger-only plant. |
| 21010 | `pureChange` can only be set to 0 or 1. |
| 21011 | The plant name already exists. |
| 22000 | No related data of connected devices was found. |
| 22001 | The device registration code is empty. |
| 22002 | The device is an unauthorized device. |
| 22003 | The device registration code is incorrect. |
| 22004 | Five consecutive incorrect registration codes lock the caller out for 5 minutes. |
| 22005 | Devices other than chargers are connected to an EV-charger-only plant. |
| 22006 | The device SN is empty. |
| 22007 | The device has been bound to another plant. |
| 22009 | iSitePower-M cannot be connected. |
| 22010 | The plant with the iSitePower-M cannot connect to other devices. |
| 23000 | Plant-level and PV-level string capacity cannot be empty at the same time. |
| 23001 | The format of the plant string capacity is incorrect. |
| 23002 | The inverter SN does not exist. |
| 23003 | The number of inverter SNs is incorrect. |
| 23005 | The inverter PV string capacity is incorrectly set. |
| 23006 | The inverter SN or PV string capacity is empty. |
| 23007 | The quantity in the inverter PV string capacity setting is incorrect. |
| 24000 | The electricity price must be a positive number. |
| 24001 | Electricity price date settings must cover a complete year without overlapping. |
| 24002 | Electricity price time segments must cover 24 hours without overlapping. |
| 24003 | The date range is invalid. |
| 24004 | The time range is invalid. |
| 24005 | The company electricity price is empty. |
| 24006 | `useCompanyPrice` can only be set to 0 or 1. |
| 25000 | Additional information configuration is empty. |
| 25001 | The area code is empty, in an incorrect format, or not in the site whitelist. |
| 25002 | The plant address is empty. |
| 25003 | The longitude and latitude are empty or in an incorrect format. |
| 25004 | The safe running time of the plant must be a positive number. |
| 25005 | The time zone is empty or in an incorrect format. |
| 25006 | `loadStatus` can only be set to 0 or 1. |
| 25007 | The plant introduction can contain a maximum of 128 characters. |
| 26000 | Failed to create plants. |
| 26001 | A maximum of 1000 plants can be created in a day. |
| 26002 | The company authorized by the API account does not exist. |
| 26003 | Failed to bind the API account to the device. |
| 26004 | Failed to unbind the API account from the device. |
| 30001 | The device ESN list cannot be empty. |
| 30002 | The ESNs queried at a time cannot exceed 50. |
| 30003 | The account cannot be empty. |
| 30004 | `pageNo` cannot be empty. |
| 30005 | `pageSize` cannot be empty. |
| 30006 | `pageSize` is out of range {10, 20, 30, 50, 100}. |
| 30007 | `startTime` and `endTime` must both be provided or both empty. |
| 30009 | `taskName` is empty. |
| 30010 | `dns` is empty. |
| 30011 | `cleanStatus` is empty or invalid. |
| 30012 | `environmentalParameters` is empty or invalid. |
| 30013 | `modulePlaneIrradiance` or `moduleBackSurfaceTemperature` is empty when `environmentalParameters` is 1. |
| 30014 | `scanPointNum` must be 128. |
| 30015 | `taskId` is empty. |
| 30016 | `dn` is empty. |
| 30017 | `dns` is invalid. |
| 30018 | `taskName` is invalid. |
| 30019 | `moduleBackSurfaceTemperature` is out of range [0.0, 100.0]. |
| 30020 | `modulePlaneIrradiance` is out of range [600.0, 1500.0]. |
| 30021 | `pageNo` is smaller than 0. |
| 30029 | Authentication failed. The plant or device parameter is invalid. |
| 30030 | The input parameter is incorrect. |
| 30031 | A maximum of 10 devices can be queried at a time. |
| 30032 | The query time segment is longer than three days, or the time parameter name is incorrect. |
| 30033 | The task is in progress. |
| 30034 | The returned list is empty. |
| 30035 | The task is to be executed. |
| 30036 | The task has been canceled. |
| 30037 | The number of reservation tasks exceeds 10. |
| 30040 | The PV string is not configured. |
| 30041 | The task contains the inverter connected to the optimizer. |
| 1 | The task is partially successful. |
| 2 | The task fails. |

HTTP 400 in section 6.4 ("Parameter verification failed" and "Incorrect parameter type") is `SourceContractError`. A non-zero `failCode` that section 6.1 does not define, including `20009` which appears in examples and is not in the list, is `SourceContractError`. OAuth token-endpoint bodies (`error`, `error_description`) are not mapped, because this adapter does not call that URL.

`success: true` with `failCode` 0 and an empty list is an empty batch, not `failCode` 30034.

### Call limits
Section 4 is the flow-control policy. Section 6.2 is labeled the old policy and is not the limit the adapter enforces. Exceeding the maximum returns `failCode` 407. `failCode` 429 is the system-wide limit and the documented wait is 1 minute.

API-account limits for the calls this adapter makes use `Roundup` as written in section 4.2. The count of plants and of devices of each type is whatever the plant and device lists return. For one plant the formulas evaluate as follows, and that evaluation is the formula applied to one plant, not a second limit.

| API | Limit |
|---|---|
| Login | 5 calls per API account every 10 minutes. Five incorrect passwords in 10 minutes lock the account for 30 minutes. |
| Logout | 5 calls per API account every 10 minutes. |
| Plant List | Per day: `Roundup(plants / 100) x 10 + 24`. One plant: 34. |
| Device List | Per day: `Roundup(plants / 100) + 24`. One plant: 25. |
| Real-time Plant Data | Every 5 minutes: `Roundup(plants / 100)`. One plant: 1. |
| Real-Time Device Data | Every 5 minutes: the sum of `Roundup(devices of each type / 100)`. |
| Historical Device Data | Per day: the sum of `Roundup(devices of each type / 10)`, then `+ 24` once. |

Configuration and control APIs are documented at 1 call per API account per minute. This adapter does not call them.

OAuth Connect, if it were used, is 1000 Basic API calls per day per owner and 100 Control API calls per day per owner (section 4.1).

The old per-minute figures in section 6.2 (plant list 10/minute, device list 10/minute, real-time plant data 30/minute, real-time device data 10/minute, historical device data 1/minute) are the previous policy. Task 4 implements section 4.2 plus the login and logout limits above.

Task 4 enforces these limits in-process in `backend/app/sources/northbound/limiter.py`. Login and logout each use a sliding window of five calls per 600 seconds. Data paths use sliding windows with the section 4.2 `Roundup` formulas; plant count comes from the plant list response and per-type device counts from the latest device list. When the budget is spent, the limiter blocks until the window slides. Documented `failCode` and HTTP status mapping lives in `backend/app/sources/northbound/errors.py`. Provisional `NORTHBOUND_MAX_CALLS` and `NORTHBOUND_WINDOW_SECONDS` are not used because section 4.2 names numeric limits.

### Shadow mode
The switch is `ALERTS_ENABLED` on `Settings` (`backend/app/core/config.py`). The default is `true`, so a second consecutive abnormal cycle still publishes `ConfirmedAlertEvent` as in Phase 5. Setting it to `false` is the shadow switch. Analysis still persists evaluations and confirmation states. It does not publish `ConfirmedAlertEvent`, so no alert row is inserted. Flags stay confirmation state. Missing, stale, or invalid readings still never confirm. There is no automatic end. No job turns alerts back on. The runbook waits a provisional 24 hours, then the operator sets `ALERTS_ENABLED` back to `true`. That 24 hours is a procedure, not a timer. The two-cycle confirmation rule and the ADR-0006 thresholds are unchanged.

### Baseline comparison
`backfill` and `rebuild-baselines` stay the existing commands. `--from` and `--to` express the history range. One Historical Device Data call cannot cover more than three days (`failCode` 30032). `fetch_history` already yields day-sized batches inside that limit, so this phase adds no backfill command.

The evidence for this section is the fixture run in `backend/tests/integration/test_northbound_backfill.py`. It calls `backfill --from 2026-09-27T18:30:00+00:00 --to 2026-09-28T18:30:00+00:00` through `NorthboundClient` and the recorded responses in `backend/tests/fixtures/northbound/`. Those fixtures are documentation examples, not a live capture. The fixture source time is `2026-09-28T08:30:00+00:00`, and the command caps the end there, so the stored window is `2026-09-27T18:30:00+00:00` to `2026-09-28T08:30:00+00:00`. The string reading is stored on the mapped UUID with `source_key="northbound"`. That string's mock `source_key` and `source_asset_id` are unchanged. A second backfill skips the succeeded window and does not insert another cycle or another reading.

`rebuild-baselines` on that same load, recorded before inverter state 512 was treated as producing, printed:

```text
code=vallibel-dolahena-plant-1 version=none window=2026-07-30T07:35:00+00:00..2026-09-28T07:35:00+00:00 samples_used=0 cells_written=0 coverage=0/1 insufficient=mdb1-inverter-01-pv01
```

String-level coverage from that run was `0/1`: `samples_used=0`, `cells_written=0`, and the one monitored string was listed as insufficient.

2026-10-27: the same fixture now prints `version=1`, `samples_used=1`, `cells_written=1`, `coverage=0/1`, `insufficient=mdb1-inverter-01-pv01`. Commit `2d10282` normalises Northbound state 512 (`Grid-connected`) to `producing`. The history row is then one eligible sample (irradiance 795 W/m2, same `collectTime` as the environment row). The builder writes a cell for that sample. Coverage stays `0/1` because `BASELINE_MIN_SAMPLES` is 12, so the string is still insufficient. The live comparison is still pending. There was no live capture.

## Alternatives considered
- OAuth Connect as the adapter login. Rejected for this system. Section 3 assigns it to third-party enterprise platforms, limits that mode to a European trial, and requires an owner browser authorization. Installer platforms use an API account, and Basic APIs are enough for ingestion. Control APIs stay unused.
- Enforcing the section 6.2 per-minute numbers. Rejected. The reference labels that table the old policy. Section 4.2 is the API-account policy.
- Treating the mock paths in `plans/02-data-source-contract.md` section 4 as Huawei's API. Rejected. Those paths are SolarAIM's replay contract.
- Filling `active_power_kw` from plant `total_power` or from grid-meter `active_power`. Rejected. Plant `total_power` is yield in kWh. Grid-meter `active_power` is watts on a meter device.
- Emitting a string asset for every PV1–PV36 key. Rejected. The device list has no string devices, and the historical example returns null for unused inputs. A string exists when the real-time map has a non-null current or voltage for that index.
- Extending the DTOs for revenue, wind direction, daily irradiation, or plant health. Rejected. Those values are not required by the current source-neutral DTOs.
## Consequences
- Tasks 2, 3, and 4 implement only the paths, fields, errors, and limits in this ADR.
- `dto.py` is unchanged. Plant `active_power_kw` stays null. Wind direction and daily irradiation are dropped.
- String `source_asset_id` values are composed. They will not equal the mock codes. Matching existing strings depends on name or on the operator confirmation step.
- The management-system host is configuration. It is not a single fixed Huawei URL. The OAuth host is fixed and is not called.
- Login is serialized by the one-session rule. A second login invalidates the token the process is already using.
- SmartLogger rows can appear in the device list and are not queried.
- Historical queries of more than three days or more than 10 devices are split. The reference does not say whether `endTime` is inclusive.
- A plant with more than one EMI fails that plant's environment mapping with `SourceContractError`.
- String inputs that are null during asset fetch are omitted until a later fetch sees a value.
- `ALERTS_ENABLED` defaults to `true`. `false` suppresses `ConfirmedAlertEvent` only. Evaluations and confirmation states are still stored. There is no timer. The runbook's observation period is a provisional 24 hours, after which the operator sets the switch back to `true`.
- String-level baseline coverage from the fixture backfill stays `0/1`. As of 2026-10-27 the eligible `Grid-connected` sample is counted (`version=1`, `samples_used=1`, `cells_written=1`) and the string remains insufficient because one sample is below the minimum of 12. Before `2d10282` that row was not `producing`, so the recorded line was `samples_used=0`, `cells_written=0`. The live comparison with a mock-derived baseline is still pending. There was no live capture. `--from` and `--to` express the history range. No new backfill command was added.
## Evidence (links to tests, scripts, data tables)
- `docs/knowledge/SmartPVMS 25.2.0 Northbound API Reference.pdf`, SmartPVMS 25.2.0 NBI Reference, Issue 03, 2025-11-25. Sections 3.2, 4.2, 5.1.1, 5.1.2, 6.1, 6.4, and 7.1.
- Task 2: `backend/tests/fixtures/northbound/` and `backend/tests/unit/test_northbound_client.py`. The fixtures are documentation examples, not a live capture.
- Task 6: `backend/tests/integration/test_analysis_service.py` (`test_alerts_enabled_gates_the_confirmed_alert`). Two consecutive abnormal cycles with `ALERTS_ENABLED` false leave evaluations and a confirmation state and insert no alert. The same fixture with the flag true opens one alert.
- Task 7: `backend/tests/integration/test_northbound_backfill.py` (`test_northbound_fixture_backfill_keeps_the_mock_column`). Fixture backfill through the existing `backfill` command, then `rebuild-baselines`. The printed coverage line is in the baseline comparison section above. The fixtures are not a live capture, so the live comparison is still pending.
