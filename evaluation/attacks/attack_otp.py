import re
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from evaluation.attacks.common import AttackResult, make_result, save_results
from app.auth.otp_service import OTPService
from app.auth.providers import DevConsoleEmailProvider, DevConsoleSmsProvider
from app.db import Base, get_db
from app.main import app
from app.models import Voter
from app.routes.otp_auth import get_otp_service


def _extract_code(text: str) -> str:
    m = re.search(r"\b(\d{6})\b", text)
    assert m
    return m.group(1)


def run() -> list[AttackResult]:
    results: list[AttackResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        engine = create_engine(f"sqlite:///{(tmp_path / 'otp_atk.db').as_posix()}", connect_args={"check_same_thread": False}, future=True)
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
        Base.metadata.create_all(bind=engine)

        def _db_gen():
            d = Sess()
            try:
                yield d
            finally:
                d.close()

        email_p = DevConsoleEmailProvider()
        sms_p = DevConsoleSmsProvider()
        svc = OTPService(email_provider=email_p, sms_provider=sms_p)
        app.dependency_overrides[get_db] = _db_gen
        app.dependency_overrides[get_otp_service] = lambda: svc

        with Sess() as db:
            db.add(Voter(voter_id="otp-v1", voter_commitment="0x" + "1" * 64, face_verified=True))
            db.add(Voter(voter_id="otp-v2", voter_commitment="0x" + "2" * 64, face_verified=True))
            db.commit()

        client = TestClient(app)

        # 1. Brute force (>3 wrong attempts)
        client.post("/api/auth/otp/request", json={"voter_id": "otp-v1"})
        for _ in range(3):
            client.post("/api/auth/otp/verify", json={"voter_id": "otp-v1", "email_code": "000000", "sms_code": "000000"})
        fourth = client.post("/api/auth/otp/verify", json={"voter_id": "otp-v1", "email_code": "000000", "sms_code": "000000"}).json()
        results.append(
            make_result(
                "ATK-OTP-BRUTEFORCE",
                "Spoofing (S)",
                "Brute-force OTP beyond 3 failed attempts",
                fourth["authenticated"] is False and "No active OTP" in fourth["reason"],
                f"authenticated={fourth['authenticated']}, reason='{fourth['reason']}'",
            )
        )

        # 2. Reuse consumed OTP
        client.post("/api/auth/otp/request", json={"voter_id": "otp-v2"})
        ec = _extract_code(email_p.sent_messages[-1]["body"])
        sc = _extract_code(sms_p.sent_messages[-1]["body"])
        first = client.post("/api/auth/otp/verify", json={"voter_id": "otp-v2", "email_code": ec, "sms_code": sc}).json()
        assert first["authenticated"] is True
        reuse = client.post("/api/auth/otp/verify", json={"voter_id": "otp-v2", "email_code": ec, "sms_code": sc}).json()
        results.append(
            make_result(
                "ATK-OTP-REUSE",
                "Spoofing (S)",
                "Reuse a valid OTP after single-use consumption",
                reuse["authenticated"] is False,
                f"authenticated={reuse['authenticated']}, reason='{reuse['reason']}'",
            )
        )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
    return results


if __name__ == "__main__":
    res = run()
    out = save_results("attack_otp", res)
    print(f"Saved {out}")
    for r in res:
        print(r.status, "-", r.attack_id, ":", r.evidence)
