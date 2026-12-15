import os

os.environ["AUTH_SECRET"] = "test-auth-secret-for-pytest"
os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("APP_URL", "https://bdsdanang.site")
os.environ.setdefault("TOKEN_ENCRYPTION_KEY", "test-token-encryption-key-for-pytest")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import build_engine, get_db
from app.main import app
from app.models import Base, Team, TeamMember, User, utcnow
from app.security import build_token_for_user, hash_password


def make_user(
    db,
    *,
    user_id: str | None = None,
    email: str,
    role: str = "super_admin",
    password: str = "StrongPass123!",
    company_id: str | None = "comp-test",
    status: str = "active",
    **extra,
) -> User:
    now = utcnow()
    user = User(
        id=user_id or f"usr-{email.split('@')[0]}",
        email=email,
        role=role,
        company_id=company_id,
        version=0,
        data=extra.pop("data", {}),
        password_hash=hash_password(password) if password and not extra.get("plain_password_hash") else None,
        token_version=extra.pop("token_version", 1),
        status=status,
        name=extra.pop("name", email.split("@")[0].title()),
        phone=extra.pop("phone", None),
        show_public_profile=extra.pop("show_public_profile", False),
        must_change_password=extra.pop("must_change_password", False),
        created_at=now,
        updated_at=now,
        **extra,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def add_team_member(db, team_id: str, user_id: str, *, status: str = "approved", lead_user_id: str | None = None):
    now = utcnow()
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        team = Team(
            id=team_id,
            name=f"Team {team_id}",
            lead_user_id=lead_user_id,
            is_platform_root=False,
            referral_code=f"REF-{team_id}".upper()[:32],
            created_at=now,
            updated_at=now,
        )
        db.add(team)
        db.flush()
    db.add(TeamMember(team_id=team_id, user_id=user_id, status=status, joined_at=now))
    db.commit()


def approve_sale(db, user, *, phone: str | None = None, status: str = "approved") -> User:
    now = utcnow()
    user.phone = phone or user.phone or "0905000001"
    user.phone_verified_at = now
    data = dict(user.data or {})
    profile = dict(data.get("sale_profile") or {})
    profile.update(
        {
            "status": status,
            "exchange_name": "Sàn Test",
            "areas": ["Nam Hòa Xuân"],
        }
    )
    data["sale_profile"] = profile
    user.data = data
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def auth_headers(user: User) -> dict:
    return {"Authorization": f"Bearer {build_token_for_user(user)}"}


@pytest.fixture()
def db_session(tmp_path):
    engine = build_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def admin(db_session) -> User:
    return make_user(db_session, email="admin@bdsdanang.site", role="super_admin", name="Admin")


@pytest.fixture()
def admin_headers(admin) -> dict:
    return auth_headers(admin)
