"""Puzzle bank in the database (serverless mode) and the database rate limit."""
import pytest
from fastapi.testclient import TestClient

from api.bank import bank_key, plan, refill
from api.store import Store
from skandi.generator import Options
from skandi.pack import latest_pack_version, load_pack_version


@pytest.fixture(scope="module")
def pack():
    return load_pack_version(latest_pack_version("bs"))


def fake_puzzle(code, pack="bs-x"):
    return {"code": code, "pack": pack, "seed": 1, "options": {}}


def test_plan_is_breadth_first(pack):
    a, b = Options(size="small", topic="kultura-sport"), Options(size="small", topic="bih-svijet")
    assert [bank_key(o) for o in plan(pack, {}, 2, [a, b])] == [bank_key(o) for o in (a, b, a, b)]
    # a already has one: b first, then one more of each
    assert [bank_key(o) for o in plan(pack, {bank_key(a): 1}, 2, [a, b])] == \
        [bank_key(o) for o in (b, a, b)]
    assert plan(pack, {bank_key(a): 2, bank_key(b): 5}, 2, [a, b]) == []


def test_all_keys_cover_the_web_defaults(pack):
    keys = [bank_key(o) for o in plan(pack, {}, 1)]
    assert keys[0] == "|medium|medium|1"  # the app's default request comes first
    assert len(keys) == len(set(keys)) == (len(pack.choosable) + 1) * 3 * 3 * 2


def test_store_take_ready(tmp_path):
    st = Store(tmp_path / "t.db")
    st.save_puzzle(fake_puzzle("aaa"), ready_key="k")
    st.save_puzzle(fake_puzzle("bbb"), ready_key="k")
    st.save_puzzle(fake_puzzle("ccc"))  # saved, not banked
    st.save_puzzle(fake_puzzle("old", pack="bs-0"), ready_key="k")
    assert st.ready_counts("bs-x") == {"k": 2}
    assert st.take_ready("bs-x", "k") == "aaa"  # oldest first
    assert st.take_ready("bs-x", "k") == "bbb"
    assert st.take_ready("bs-x", "k") is None
    assert st.get_puzzle("aaa") is not None  # taken puzzles stay readable for share links
    st.prune("bs-x", live_before=0)
    assert st.ready_counts("bs-0") == {}


def test_store_hit_live(tmp_path):
    st = Store(tmp_path / "t.db")
    assert st.hit_live("ip1", limit=2, window=3600)
    assert st.hit_live("ip1", limit=2, window=3600)
    assert not st.hit_live("ip1", limit=2, window=3600)
    assert st.hit_live("ip2", limit=2, window=3600)
    assert st.hit_live("ip1", limit=2, window=0)  # nothing inside an empty window


def test_refill_tops_up_and_stops(tmp_path, pack):
    st = Store(tmp_path / "t.db")
    opts = [Options(size="small", topic="kultura-sport")]
    r = refill(st, pack, per_key=2, budget=120, options=opts)
    assert r["built"] == 2 and r["missing"] == 0
    assert st.ready_counts(pack.version) == {bank_key(opts[0]): 2}
    assert refill(st, pack, per_key=2, budget=120, options=opts)["built"] == 0
    assert refill(st, pack, per_key=5, budget=0, options=opts)["built"] == 0  # no time left


@pytest.fixture
def sync_app(tmp_path, monkeypatch):
    """The API as on Vercel: no worker pool, bank in the database."""
    from api import main
    monkeypatch.setattr(main, "SYNC", True)
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "sync.db")
    saved = dict(main.state)
    main.state.clear()
    try:
        yield main
    finally:
        main.state.clear()
        main.state.update(saved)


def test_sync_mode_serves_from_bank(sync_app, monkeypatch, pack):
    c = TestClient(sync_app.app)
    opts = Options(size="large", topic="kultura-sport")
    puzzle = sync_app.build_puzzle(pack, opts, 7)
    sync_app.S()["store"].save_puzzle(puzzle, ready_key=bank_key(opts))
    assert c.get("/api/health").json()["bank"] == {"ready": 1, "keys": 1}

    def no_live(*a, **k):
        raise AssertionError("built live although the bank had a puzzle")
    monkeypatch.setattr(sync_app, "build_puzzle", no_live)
    r = c.post("/api/puzzles", json={"topic": "kultura-sport", "size": "large"}).json()
    assert r == {"status": "ready", "code": puzzle["code"]}
    assert c.get("/api/health").json()["bank"] == {"ready": 0, "keys": 0}


def test_live_rate_limit_is_in_the_database(sync_app, monkeypatch):
    monkeypatch.setattr(sync_app, "LIVE_LIMIT_PER_HOUR", 1)
    c = TestClient(sync_app.app)
    body = {"topic": "bih-svijet", "size": "small"}
    assert c.post("/api/puzzles", json=body).status_code == 200
    assert c.post("/api/puzzles", json=body).status_code == 429
    assert sync_app.S()["store"]._db.execute("SELECT COUNT(*) FROM live_hit").fetchone()[0] == 1


def test_refill_route_needs_cron_secret(sync_app, monkeypatch):
    c = TestClient(sync_app.app)
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert c.post("/api/internal/refill").status_code == 404
    monkeypatch.setenv("CRON_SECRET", "s3cret-s3cret-s3cret")
    assert c.post("/api/internal/refill").status_code == 401
    assert c.post("/api/internal/refill", headers={"Authorization": "Bearer wrong"}).status_code == 401
    monkeypatch.setattr(sync_app, "BANK_BUDGET", 0)
    r = c.post("/api/internal/refill", headers={"Authorization": "Bearer s3cret-s3cret-s3cret"})
    assert r.status_code == 200 and r.json()["built"] == 0


def test_refill_passes_bank_fills(tmp_path, pack, monkeypatch):
    from api import bank
    seen = []
    real = bank.build_puzzle

    def spy(p, opts, seed, fills=None):
        seen.append(fills)
        return real(p, opts, seed, fills=fills)

    monkeypatch.setattr(bank, "build_puzzle", spy)
    refill(Store(tmp_path / "t.db"), pack, per_key=1, budget=120,
           options=[Options(size="small", topic="bih-svijet")], fills=3)
    refill(Store(tmp_path / "u.db"), pack, per_key=1, budget=120,
           options=[Options(size="small", topic="bih-svijet")])
    assert seen == [3, bank.BANK_FILLS]


def test_bank_puzzle_reloads_from_code(tmp_path, pack):
    st = Store(tmp_path / "t.db")
    o = Options(size="small", topic="kultura-sport")
    refill(st, pack, per_key=1, budget=120, options=[o], fills=4)
    code = st.take_ready(pack.version, bank_key(o))
    p = st.get_puzzle(code)
    assert p["code"] == code and p["stats"]["fillsCompared"] <= 4
