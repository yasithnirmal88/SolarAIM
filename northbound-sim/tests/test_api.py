from conftest import CODE, USER, call, login, ms

INVERTER = 22858218
EMI = 23301805
LOGGER = 22858210
PLANT = "NE=33000001"


def test_login_returns_token_header_and_documented_envelope(client):
    response = client.post("/thirdData/login", json={"userName": USER, "systemCode": CODE})
    body = response.json()
    assert body["success"] is True and body["failCode"] == 0
    assert body["data"] is None
    assert body["params"]["currentTime"] == ms("2026-09-28T12:00:00")
    assert "systemCode" not in body["params"]
    assert response.headers["XSRF-TOKEN"]
    assert "XSRF-TOKEN" in response.headers.get("set-cookie", "")


def test_wrong_password_is_20400_and_five_lock_the_account(client):
    for _ in range(5):
        body = client.post("/thirdData/login", json={"userName": USER, "systemCode": "nope"}).json()
        assert body["failCode"] == 20400 and body["success"] is False
    locked = client.post("/thirdData/login", json={"userName": USER, "systemCode": CODE}).json()
    assert locked["failCode"] == 20400


def test_data_call_needs_the_live_token(client):
    assert call(client, "stations", {"pageNo": 1}, None)["failCode"] == 305
    first = login(client)
    assert call(client, "stations", {"pageNo": 1}, first)["failCode"] == 0
    second = login(client)  # one online session: the first token is invalid now
    assert call(client, "stations", {"pageNo": 1}, first)["failCode"] == 305
    assert call(client, "stations", {"pageNo": 1}, second)["failCode"] == 0


def test_logout_expires_the_token(client):
    token = login(client)
    assert call(client, "logout", {"xsrfToken": token}, token)["failCode"] == 0
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 305


def test_plant_list_and_device_list(client):
    token = login(client)
    plants = call(client, "stations", {"pageNo": 1}, token)["data"]
    assert plants["pageCount"] == 1 and plants["total"] == 1 and plants["pageSize"] == 100
    plant = plants["list"][0]
    assert plant["plantCode"] == PLANT
    assert plant["plantName"] == "Vallibel Dolahena - Plant 1"
    devices = call(client, "getDevList", {"stationCodes": PLANT}, token)["data"]
    by_id = {d["id"]: d for d in devices}
    assert by_id[INVERTER]["devTypeId"] == 1
    assert by_id[INVERTER]["esnCode"] == "BN2531044120"
    assert by_id[INVERTER]["devName"] == "MDB1 - Inverter-01"
    assert by_id[EMI]["devTypeId"] == 10
    assert by_id[LOGGER]["devTypeId"] == 2
    assert all(d["stationCode"] == PLANT for d in devices)
    assert call(client, "getDevList", {"stationCodes": ""}, token)["failCode"] == 20010
    assert call(client, "getDevList", {"stationCodes": "NE=1"}, token)["failCode"] == 20007


def test_real_time_inverter_data(client):
    token = login(client)
    body = call(client, "getDevRealKpi", {"devIds": str(INVERTER), "devTypeId": 1}, token)
    assert body["failCode"] == 0
    row = body["data"][0]
    assert row["devId"] == INVERTER
    item = row["dataItemMap"]
    assert all(item[f"pv{n}_u"] is not None for n in range(1, 29))
    assert all(item[f"pv{n}_u"] is None and item[f"pv{n}_i"] is None for n in range(29, 37))
    assert item["inverter_state"] == 512.0
    assert "collectTime" not in row
    by_sn = call(client, "getDevRealKpi", {"sns": "BN2531044120", "devTypeId": 1}, token)
    assert by_sn["data"][0]["devId"] == INVERTER


def test_device_type_errors(client):
    token = login(client)
    assert call(client, "getDevRealKpi", {"devIds": str(INVERTER)}, token)["failCode"] == 20008
    assert call(client, "getDevRealKpi", {"devIds": str(LOGGER), "devTypeId": 2}, token)["failCode"] == 20013
    assert call(client, "getDevRealKpi", {"devIds": str(EMI), "devTypeId": 1}, token)["failCode"] == 20006
    assert call(client, "getDevRealKpi", {"devTypeId": 1}, token)["failCode"] == 20005


def test_history_rows_are_5_minute_and_stop_at_the_clock(client):
    token = login(client)
    body = call(
        client,
        "getDevHistoryKpi",
        {"devIds": str(INVERTER), "devTypeId": 1, "startTime": ms("2026-09-28T00:00:00"), "endTime": ms("2026-09-29T00:00:00")},
        token,
    )
    assert body["failCode"] == 0
    times = [row["collectTime"] for row in body["data"]]
    assert times == sorted(times)
    assert max(times) <= ms("2026-09-28T12:00:00")
    assert all(b - a >= 300_000 and (b - a) % 300_000 == 0 for a, b in zip(times, times[1:], strict=False))
    assert {row["devId"] for row in body["data"]} == {INVERTER}
    states = {row["dataItemMap"]["inverter_state"] for row in body["data"]}
    assert 512.0 in states and 40960.0 in states


def test_history_emi_keys(client):
    token = login(client)
    body = call(
        client,
        "getDevHistoryKpi",
        {"devIds": str(EMI), "devTypeId": 10, "startTime": ms("2026-09-28T09:00:00"), "endTime": ms("2026-09-28T09:10:00")},
        token,
    )
    rows = body["data"]
    assert [r["collectTime"] for r in rows] == [ms("2026-09-28T09:00:00"), ms("2026-09-28T09:05:00"), ms("2026-09-28T09:10:00")]
    assert set(rows[0]["dataItemMap"]) >= {"radiant_line", "temperature", "pv_temperature", "wind_speed"}


def test_history_limits(client):
    token = login(client)
    base = {"devIds": str(INVERTER), "devTypeId": 1}
    start = ms("2026-09-25T00:00:00")
    assert call(client, "getDevHistoryKpi", {**base, "startTime": start, "endTime": start}, token)["failCode"] == 20604
    assert call(client, "getDevHistoryKpi", {**base, "startTime": start, "endTime": start + 3 * 86_400_000 + 1}, token)["failCode"] == 30032
    assert call(client, "getDevHistoryKpi", {**base, "startTime": -1, "endTime": start}, token)["failCode"] == 20605
    assert call(client, "getDevHistoryKpi", {**base, "endTime": start}, token)["failCode"] == 20012
    eleven = ",".join([str(INVERTER)] * 11)
    assert call(client, "getDevHistoryKpi", {"devIds": eleven, "devTypeId": 1, "startTime": start, "endTime": start + 1}, token)["failCode"] == 30031


def test_station_real_kpi_uses_the_logger_at_the_clock(client):
    token = login(client)
    body = call(client, "getStationRealKpi", {"stationCodes": PLANT}, token)
    item = body["data"][0]["dataItemMap"]
    assert body["data"][0]["stationCode"] == PLANT
    assert isinstance(item["day_power"], float) and isinstance(item["total_power"], float)
    assert item["real_health_state"] == 3
    assert body["params"]["currentTime"] == ms("2026-09-28T12:00:00")


def test_clock_control_and_data_delay(make_client):
    client = make_client(data_delay_seconds=600)
    token = login(client)
    rows = call(
        client,
        "getDevHistoryKpi",
        {"devIds": str(EMI), "devTypeId": 10, "startTime": ms("2026-09-28T11:00:00"), "endTime": ms("2026-09-28T13:00:00")},
        token,
    )["data"]
    assert max(r["collectTime"] for r in rows) == ms("2026-09-28T11:50:00")
    moved = client.post("/sim/clock", json={"at": "2026-09-28T13:00:00+05:30"}).json()
    assert moved["now"].startswith("2026-09-28T13:00:00")
    status = client.get("/sim/status").json()
    assert status["clock"]["currentTime"] == ms("2026-09-28T13:00:00")


def test_enforced_limits_return_407(make_client):
    client = make_client(enforce_limits=True)
    token = login(client)
    assert call(client, "getStationRealKpi", {"stationCodes": PLANT}, token)["failCode"] == 0
    assert call(client, "getStationRealKpi", {"stationCodes": PLANT}, token)["failCode"] == 407
    for _ in range(4):
        login(client)
    body = client.post("/thirdData/login", json={"userName": USER, "systemCode": CODE}).json()
    assert body["failCode"] == 407
    limits = client.get("/sim/status").json()["limits"]
    assert limits["/thirdData/getDevHistoryKpi"]["max"] == 3 + 24


def test_injected_faults(client):
    token = login(client)
    client.post("/sim/faults", json={"failCode": 407, "count": 2, "path": "/thirdData/stations"})
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 407
    assert call(client, "getDevList", {"stationCodes": PLANT}, token)["failCode"] == 0
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 407
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 0
    client.post("/sim/faults", json={"failCode": 305, "count": 1})
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 305
    assert call(client, "stations", {"pageNo": 1}, token)["failCode"] == 305  # token was expired
    counts = client.get("/sim/calls").json()["counts"]
    assert counts["/thirdData/stations"]["407"] == 2


def test_bad_json_is_http_400(client):
    response = client.post("/thirdData/stations", content=b"[1,2]", headers={"Content-Type": "application/json"})
    assert response.status_code == 400


def test_control_can_be_disabled(make_client):
    client = make_client(control_enabled=False)
    assert client.get("/sim/status").status_code == 404
    assert client.get("/health").json()["status"] == "ok"
