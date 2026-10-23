from app.sources.northbound.limiter import NorthboundCallLimiter, SlidingWindowLimiter


def test_sliding_window_blocks_once_the_budget_is_spent() -> None:
    clock = [0.0]
    sleeps: list[float] = []

    def now() -> float:
        return clock[0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    limiter = SlidingWindowLimiter(2, 60.0)
    limiter.acquire(now, sleep)
    limiter.acquire(now, sleep)
    limiter.acquire(now, sleep)

    assert sleeps == [60.0]


def test_login_path_uses_the_login_bucket() -> None:
    clock = [0.0]
    sleeps: list[float] = []

    def now() -> float:
        return clock[0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    limiter = NorthboundCallLimiter(login_max_calls=1, login_window_seconds=30.0)
    limiter.acquire("/thirdData/login", now=now, sleep=sleep)
    limiter.acquire("/thirdData/login", now=now, sleep=sleep)

    assert sleeps == [30.0]


def test_count_updates_keep_a_spent_data_window() -> None:
    clock = [0.0]
    sleeps: list[float] = []

    def now() -> float:
        return clock[0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    limiter = NorthboundCallLimiter(plant_count=1)
    limiter.acquire("/thirdData/getStationRealKpi", now=now, sleep=sleep)
    limiter.set_plant_count(1)
    limiter.set_device_count(1, 9)
    limiter.set_device_count(10, 1)
    limiter.acquire("/thirdData/getStationRealKpi", now=now, sleep=sleep)

    assert sleeps == [300.0]
