import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import os
    os.environ["SKANDI_DB"] = str(tmp_path_factory.mktemp("db") / "test.db")
    os.environ["SKANDI_WARM"] = "0"
    os.environ["SKANDI_POOL_TARGET"] = "1"
    from api import main
    main.DB_PATH = main.Path(os.environ["SKANDI_DB"])
    with TestClient(main.app) as c:
        yield c


def wait_for(client, job_id, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        st = client.get(f"/api/jobs/{job_id}").json()
        if st["status"] != "pending":
            return st
        time.sleep(0.3)
    raise AssertionError("job did not finish")


def test_topics(client):
    r = client.get("/api/topics?lang=bs").json()
    assert {t["slug"] for t in r["topics"]} == {"nauka-priroda", "bih-svijet", "kultura-sport"}
    assert client.get("/api/topics?lang=de").status_code == 404


def test_generate_fetch_and_report(client):
    r = client.post("/api/puzzles", json={"topic": "kultura-sport", "size": "small"}).json()
    if r["status"] == "pending":
        st = wait_for(client, r["jobId"])
        assert st["status"] == "ready", st
        code = st["code"]
    else:
        code = r["code"]
    p = client.get(f"/api/puzzles/{code}").json()
    assert p["code"] == code and p["width"] == 9 and p["clues"]
    clue = p["clues"][0]
    for _ in range(3):
        rr = client.post("/api/reports", json={"code": code, "clueId": clue["id"],
                                                "clueKey": clue["clueKey"], "reason": "netačno"})
        assert rr.status_code == 201
    hidden = client.get(f"/api/puzzles/{code}").json()["clues"][0]
    assert hidden.get("hidden") is True


def test_pool_serves_ready_puzzle(client):
    body = {"topic": "kultura-sport", "size": "small", "difficulty": "easy"}
    client.post("/api/puzzles", json=body)  # starts a refill for this key
    end = time.time() + 60
    while time.time() < end:
        if client.get("/api/health").json()["pool"]["ready"].get("kultura-sport|small|easy|True"):
            break
        time.sleep(0.5)
    r = client.post("/api/puzzles", json=body).json()
    assert r["status"] == "ready"
    assert client.get(f"/api/puzzles/{r['code']}").status_code == 200


def test_bad_requests(client):
    assert client.post("/api/puzzles", json={"topic": "nope"}).status_code == 400
    assert client.post("/api/puzzles", json={"size": "huge"}).status_code == 400
    assert client.get("/api/puzzles/doesnotexist").status_code == 404


def test_sync_mode_generates_in_request(tmp_path, monkeypatch):
    """Vercel mode: no worker pool, the puzzle is built inside POST /api/puzzles."""
    from api import main
    monkeypatch.setattr(main, "SYNC", True)
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "sync.db")
    saved = dict(main.state)
    main.state.clear()
    try:
        c = TestClient(main.app)
        r = c.post("/api/puzzles", json={"topic": "bih-svijet", "size": "small"}).json()
        assert r["status"] == "ready", r
        p = c.get(f"/api/puzzles/{r['code']}").json()
        assert p["width"] == 9 and p["clues"]
        h = c.get("/api/health").json()
        assert h["mode"] == "sync" and h["pool"] is None
        assert c.get("/api/jobs/whatever").status_code == 404
    finally:
        main.state.clear()
        main.state.update(saved)


def test_seen_clues_are_swapped_on_fetch(client):
    r = client.post("/api/puzzles", json={"topic": "bih-svijet", "size": "small"}).json()
    code = r["code"] if r["status"] == "ready" else wait_for(client, r["jobId"])["code"]
    plain = client.get(f"/api/puzzles/{code}").json()
    seen = ",".join(c["clueKey"] for c in plain["clues"])
    swapped = client.get(f"/api/puzzles/{code}", params={"seen": seen}).json()
    assert [c["id"] for c in swapped["clues"]] == [c["id"] for c in plain["clues"]]
    assert any(a["text"] != b["text"] for a, b in zip(swapped["clues"], plain["clues"]))
    assert client.get(f"/api/puzzles/{code}", params={"seen": "1:x,<script>"}).status_code == 200
    assert client.get(f"/api/puzzles/{code}").json()["clues"] == plain["clues"]  # stored puzzle unchanged


def test_source_categories_are_neither_listed_nor_requestable(client):
    slugs = {t["slug"] for t in client.get("/api/topics?lang=bs").json()["topics"]}
    assert not slugs & {"knjizevnost", "bih", "muzika", "hrana"} and "bih-svijet" in slugs
    for old in ("knjizevnost", "muzika"):
        assert client.post("/api/puzzles", json={"topic": old, "size": "small"}).status_code == 400


def test_special_edition_keeps_its_clues(client):
    from api import main
    from skandi.generator import Options
    from skandi.puzzle import build_puzzle
    p = build_puzzle(main.S()["pack"], Options(size="small"), 7)
    p["code"] = "edtest1"
    p["edition"] = {"code": "edtest1", "kicker": "POSEBNO IZDANJE", "subtitle": "Test"}
    main.S()["store"].save_puzzle(p)
    seen = ",".join(c["clueKey"] for c in p["clues"])
    got = client.get("/api/puzzles/edtest1", params={"seen": seen}).json()
    assert [c["text"] for c in got["clues"]] == [c["text"] for c in p["clues"]]
