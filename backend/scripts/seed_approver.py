import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.auth.audit_service import append_audit_log
from app.auth.password_service import hash_password
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import ApproverAccount


def seed_approver() -> None:
    if not settings.approver_initial_password:
        raise RuntimeError("APPROVER_INITIAL_PASSWORD must be set in .env")
    Base.metadata.create_all(bind=engine)
    pwd_hash = hash_password(settings.approver_initial_password)
    with SessionLocal() as db:
        existing = db.query(ApproverAccount).filter(ApproverAccount.username == settings.approver_username).first()
        if existing is None:
            db.add(
                ApproverAccount(
                    username=settings.approver_username,
                    email=settings.approver_email,
                    password_hash=pwd_hash,
                    must_change_password=True,
                )
            )
            action_reason = "Seeded initial approver account"
        else:
            existing.email = settings.approver_email
            existing.password_hash = pwd_hash
            existing.must_change_password = True
            action_reason = "Reset approver seed credentials"
        append_audit_log(db, settings.approver_username, "APPROVER_SEEDED", "SUCCESS", action_reason, actor_role="system")
        db.commit()
    print(f"Approver '{settings.approver_username}' seeded (must_change_password=True).")


if __name__ == "__main__":
    seed_approver()
