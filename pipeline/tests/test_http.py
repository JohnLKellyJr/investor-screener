from screener.http import Fetcher


class FakeResp:
    def __init__(self, code):
        self.status_code = code
        self.headers = {}


class FakeSession:
    def __init__(self, code):
        self.code, self.calls, self.headers = code, 0, {}

    def get(self, *a, **k):
        self.calls += 1
        return FakeResp(self.code)


def test_breaker_stops_calling_a_dead_host(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    f = Fetcher("test a@b.c", retries={"dead.example": 0})
    f.session = FakeSession(503)
    for _ in range(Fetcher.BREAKER_LIMIT + 10):
        assert f.get("https://dead.example/x") is None
    assert f.session.calls == Fetcher.BREAKER_LIMIT
    assert f.stats["dead.example"]["skipped_host_down"] == 10


def test_404_is_not_a_failure(monkeypatch):
    f = Fetcher("test a@b.c")
    f.session = FakeSession(404)
    for _ in range(Fetcher.BREAKER_LIMIT + 5):
        f.get("https://sec.example/x")
    assert not f.host_down("sec.example")
