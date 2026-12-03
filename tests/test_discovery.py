import json

import pixivdiscovery as D

UA = "test-ua/0.1"
URL_FMT = "https://example.com/ajax/thing/%d"


def _resp(exists, deleted=False):
    if exists:
        return json.dumps({"error": False, "body": {"ok": True}}).encode()
    if deleted:
        return json.dumps({"error": True, "message": "deleted"}).encode()
    return json.dumps({"error": True, "message": ""}).encode()


def test_id_exists_true_for_ok_response(monkeypatch):
    monkeypatch.setattr(D, "fetch", lambda url, ua, retries=4, log=print: (200, _resp(True)))
    assert D.id_exists(URL_FMT, 100, UA) is True


def test_id_exists_true_for_deleted_response(monkeypatch):
    monkeypatch.setattr(D, "fetch",
                        lambda url, ua, retries=4, log=print: (200, _resp(False, deleted=True)))
    assert D.id_exists(URL_FMT, 100, UA) is True


def test_id_exists_false_for_never_issued(monkeypatch):
    monkeypatch.setattr(D, "fetch", lambda url, ua, retries=4, log=print: (200, _resp(False)))
    assert D.id_exists(URL_FMT, 999999999, UA) is False


def test_id_exists_false_for_non_200(monkeypatch):
    monkeypatch.setattr(D, "fetch", lambda url, ua, retries=4, log=print: (500, b""))
    assert D.id_exists(URL_FMT, 1, UA) is False


def test_id_exists_false_for_malformed_json(monkeypatch):
    monkeypatch.setattr(D, "fetch", lambda url, ua, retries=4, log=print: (200, b"not json"))
    assert D.id_exists(URL_FMT, 1, UA) is False


def test_exists_confirmed_true_if_any_in_run_exists(monkeypatch):
    existing = {105}
    monkeypatch.setattr(D, "id_exists",
                        lambda url_fmt, i, ua, log=print: i in existing)
    assert D.exists_confirmed(URL_FMT, 100, 10, UA) is True


def test_exists_confirmed_false_if_entire_run_missing(monkeypatch):
    monkeypatch.setattr(D, "id_exists", lambda url_fmt, i, ua, log=print: False)
    assert D.exists_confirmed(URL_FMT, 100, 10, UA) is False


def test_detect_frontier_coarse_then_fine_search(monkeypatch):
    REAL_FRONTIER = 12_000_000
    calls = []

    def fake_exists(url_fmt, iid, ua, log=print):
        calls.append(iid)
        return iid <= REAL_FRONTIER

    monkeypatch.setattr(D, "id_exists", fake_exists)
    frontier = D.detect_frontier(URL_FMT, UA, margin=0, coarse_step=5_000_000,
                                 confirm_run=5)
    assert abs(frontier - REAL_FRONTIER) <= 5
    assert len(calls) < 500


def test_detect_frontier_survives_a_local_gap_near_the_true_frontier(monkeypatch):
    """The actual bug this module fixes -- see its docstring: a scattered,
    narrower-than-confirm_run gap must not be mistaken for the real
    frontier (real example found live: novel id 230, and the whole
    1,000,000-1,000,005 range, both don't exist despite surrounding ids
    existing fine)."""
    REAL_FRONTIER = 12_000_000
    GAP_START, GAP_WIDTH = 8_000_000, 3

    def fake_exists(url_fmt, iid, ua, log=print):
        if GAP_START <= iid < GAP_START + GAP_WIDTH:
            return False
        return iid <= REAL_FRONTIER

    monkeypatch.setattr(D, "id_exists", fake_exists)
    frontier = D.detect_frontier(URL_FMT, UA, margin=0, coarse_step=5_000_000,
                                 confirm_run=10)
    assert abs(frontier - REAL_FRONTIER) <= 10


def test_detect_frontier_applies_margin(monkeypatch):
    monkeypatch.setattr(D, "id_exists", lambda url_fmt, iid, ua, log=print: iid <= 500)
    frontier = D.detect_frontier(URL_FMT, UA, margin=100, coarse_step=200,
                                 confirm_run=5)
    assert abs(frontier - 600) <= 5


def test_detect_frontier_raises_if_seed_itself_missing(monkeypatch):
    monkeypatch.setattr(D, "id_exists", lambda url_fmt, iid, ua, log=print: False)
    try:
        D.detect_frontier(URL_FMT, UA, seed=1)
        raise AssertionError("expected RuntimeError")
    except RuntimeError as exc:
        assert "does not exist" in str(exc)


def test_fetch_retries_on_network_error(monkeypatch):
    attempts = {"n": 0}

    class _FakeResp:
        def __init__(self, body):
            self._body = body
            self.status = 200

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise OSError("connection reset")
        return _FakeResp(b"ok")

    monkeypatch.setattr(D.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(D.time, "sleep", lambda s: None)
    status, body = D.fetch("https://example.com/x", UA)
    assert status == 200
    assert body == b"ok"
    assert attempts["n"] == 3
