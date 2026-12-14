from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from app.models import ElectionRecord
from app.routes import election as election_route
from tests._db_helper import make_test_session_factory


def test_mark_stale_elections_on_startup_and_filtering(tmp_path, monkeypatch):
    _engine, TestingSession, override_get_db = make_test_session_factory(tmp_path, "stale_test.db")
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestingSession() as db:
            e_old = ElectionRecord(
                onchain_id=1,
                title="Old Chain Election",
                state="Open",
                contract_address="0x1111111111111111111111111111111111111111",
                deployment_id="old-deploy-id",
            )
            e_curr = ElectionRecord(
                onchain_id=2,
                title="Current Chain Election",
                state="Open",
                contract_address="0x5FbDB2315678afecb367f032d93F642f64180aa3",
                deployment_id="curr-deploy-id",
            )
            db.add_all([e_old, e_curr])
            db.commit()

        monkeypatch.setattr(
            election_route,
            "get_deployment_config",
            lambda force_refresh=False: {
                "contractAddress": "0x5FbDB2315678afecb367f032d93F642f64180aa3",
                "deploymentId": "curr-deploy-id",
            },
        )
        monkeypatch.setattr(election_route, "get_code_at_address", lambda _addr: "0x60806040")

        with TestingSession() as db:
            marked = election_route.mark_stale_elections_on_startup(db)
            assert marked == 1

        client = TestClient(app)
        voter_list = client.get("/api/election/list")
        assert voter_list.status_code == 200
        voter_titles = [row["title"] for row in voter_list.json()]
        assert "Current Chain Election" in voter_titles
        assert "Old Chain Election" not in voter_titles

        admin_list = client.get("/api/election/list?include_stale=true")
        assert admin_list.status_code == 200
        by_title = {row["title"]: row["state"] for row in admin_list.json()}
        assert by_title["Old Chain Election"] == "STALE"
        assert by_title["Current Chain Election"] == "Open"
    finally:
        app.dependency_overrides.clear()
