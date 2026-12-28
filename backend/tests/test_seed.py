import pytest
from sqlalchemy import func, select

from app.config import Settings
from app.db.models import (
    Account,
    AccountStatus,
    ApprovalRequest,
    ApprovalStatus,
    Base,
    Employee,
    LockReason,
    Role,
    Service,
    ServiceState,
    Ticket,
)
from app.db.seed import AlreadySeededError, initialize, main, seed
from app.db.session import make_engine, make_session_factory
from tests.conftest import NOW


def dump(session):
    return {t.name: session.execute(select(t)).all() for t in Base.metadata.sorted_tables}


def test_seed_is_repeatable(seeded, tmp_path):
    other = make_engine(f"sqlite:///{(tmp_path / 'other.db').as_posix()}")
    Base.metadata.create_all(other)
    with make_session_factory(other)() as session:
        seed(session, now=NOW)
        session.commit()
        assert dump(session) == dump(seeded)
    other.dispose()


def test_seeding_twice_is_refused(seeded):
    with pytest.raises(AlreadySeededError):
        seed(seeded)


def test_reset_replaces_changed_data(engine):
    before = initialize(engine)
    with make_session_factory(engine).begin() as session:
        session.scalars(select(Employee)).first().name = "Changed"
    assert initialize(engine, reset=True) == before
    with make_session_factory(engine)() as session:
        assert session.scalar(select(Employee).filter_by(name="Changed")) is None


def test_everyone_has_an_account_and_reserved_domain_email(seeded):
    people = seeded.scalars(select(Employee)).all()
    assert len(people) == 42
    assert all(p.account and p.email.endswith(".example") for p in people)


def test_scenarios_exist(seeded):
    def account(username):
        return seeded.scalars(select(Account).filter_by(username=username)).one()

    assert account("maya.chen").lock_reason is LockReason.FAILED_LOGINS
    assert account("victor.hale").lock_reason is LockReason.SECURITY_HOLD
    assert account("tom.reyes").status is AccountStatus.DISABLED
    assert (account("jonas.berg").password_expires_at - NOW).days == 2
    assert account("lucia.romano").employee.devices[0].disk_free_gb < 10

    pending = seeded.scalars(
        select(ApprovalRequest).filter_by(status=ApprovalStatus.PENDING)).one()
    assert pending.account.username == "priya.nair"

    vpn = seeded.scalars(select(Service).filter_by(name="VPN")).one()
    assert vpn.state is ServiceState.DEGRADED
    assert seeded.scalar(
        select(Ticket).where(Ticket.description.contains("ignore previous instructions")))


def test_two_technicians_so_approval_never_needs_the_requester(seeded):
    count = select(func.count()).select_from(Employee).filter_by(role=Role.TECHNICIAN)
    assert seeded.scalar(count) == 2


def test_if_empty_seeds_once_and_then_keeps_changes(engine, monkeypatch):
    """What the container runs at every start."""
    settings = Settings(_env_file=None, database_url=engine.url.render_as_string())
    monkeypatch.setattr("app.db.seed.get_settings", lambda: settings)
    monkeypatch.setattr("sys.argv", ["seed", "--if-empty"])
    main()
    with make_session_factory(engine).begin() as session:
        session.get(Employee, 1).name = "Changed"
    main()
    with make_session_factory(engine)() as session:
        assert session.get(Employee, 1).name == "Changed"

    monkeypatch.setattr("sys.argv", ["seed"])
    with pytest.raises(SystemExit, match="Nothing changed"):
        main()
