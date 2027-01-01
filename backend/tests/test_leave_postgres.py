"""Opt-in PostgreSQL integration coverage for Leave Management transactions."""

from __future__ import annotations

import os
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Callable

import pytest
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import AuthenticatedPrincipal
from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.designation import Designation
from app.models.employee import Employee
from app.models.leave_balance import LeaveBalance
from app.models.leave_request import LeaveRequest
from app.models.leave_type import LeaveType
from app.models.user import User
from app.repositories.leave_balance import LeaveBalanceRepository
from app.repositories.leave_request import LeaveRequestRepository
from app.repositories.leave_type import LeaveTypeRepository
from app.schemas.leave_balance import LeaveBalanceUpdate
from app.schemas.leave_request import LeaveRequestCreate
from app.schemas.leave_type import LeaveTypeUpdate
from app.services.leave_balance import LeaveBalancePersistenceError, LeaveBalanceService
from app.services.leave_request import (
    InactiveLeaveType,
    LeaveRequestPersistenceError,
    LeaveRequestService,
)
from app.services.leave_type import (
    LeaveTypeHistoryConflict,
    LeaveTypePersistenceError,
    LeaveTypeService,
)


_OPT_IN = os.environ.get("EMPLOYEE360_RUN_POSTGRES_INTEGRATION") == "1"
_URL_ENV = "POSTGRES_TEST_DATABASE_URL"
_WAIT_SECONDS = 5
_WORKER_JOIN_SECONDS = 20

pytestmark = [
    pytest.mark.postgres_integration,
    pytest.mark.skipif(
        not _OPT_IN,
        reason="Set EMPLOYEE360_RUN_POSTGRES_INTEGRATION=1 to opt in explicitly.",
    ),
]


@dataclass(frozen=True)
class IntegrationRecords:
    department_id: int
    designation_id: int
    employee_id: int
    user_id: int
    leave_type_id: int
    name_suffix: str


@dataclass
class _RaceControl:
    acquired: threading.Event = field(default_factory=threading.Event)
    waiter_at_lock: threading.Event = field(default_factory=threading.Event)
    release: threading.Event = field(default_factory=threading.Event)


@dataclass(frozen=True)
class _WorkerOutcome:
    value: Any = None
    error: BaseException | None = None


def _database_url_from_environment() -> str:
    raw_url = os.environ.get(_URL_ENV)
    if not raw_url:
        raise RuntimeError(f"{_URL_ENV} is required when PostgreSQL integration is enabled.")
    try:
        url = make_url(raw_url)
    except Exception:
        raise RuntimeError(f"{_URL_ENV} is not a valid SQLAlchemy URL.") from None

    if url.get_backend_name() != "postgresql":
        raise RuntimeError(f"{_URL_ENV} must use PostgreSQL.")
    if url.database != "employee360_test":
        raise RuntimeError(f"{_URL_ENV} must target database employee360_test.")
    if url.host != "localhost" or url.port not in (None, 5432):
        raise RuntimeError(f"{_URL_ENV} must target the verified localhost:5432 endpoint.")
    if url.username != "postgres":
        raise RuntimeError(f"{_URL_ENV} must use the verified postgres test role.")
    return raw_url


@pytest.fixture(scope="module")
def postgres_engine() -> Any:
    """Create an isolated test engine after URL and live database checks."""
    raw_url = _database_url_from_environment()
    engine = create_engine(
        raw_url,
        pool_size=4,
        max_overflow=0,
        pool_timeout=4,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
        isolation_level="READ COMMITTED",
        connect_args={
            "connect_timeout": 4,
            "options": (
                "-c lock_timeout=5s "
                "-c statement_timeout=10s "
                "-c idle_in_transaction_session_timeout=15s"
            ),
        },
        echo=False,
        hide_parameters=True,
    )
    try:
        # This is the only query before confirming the live target. The engine
        # is built solely from POSTGRES_TEST_DATABASE_URL, never application config.
        with engine.connect() as connection:
            actual_database, schema_exists = connection.execute(
                text(
                    "SELECT current_database(), "
                    "EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'employee360')"
                )
            ).one()
        if actual_database != "employee360_test":
            raise RuntimeError("Connected PostgreSQL database is not employee360_test.")
        if not schema_exists:
            raise RuntimeError("The employee360 schema is missing from employee360_test.")
    except Exception:
        engine.dispose()
        raise RuntimeError(
            "PostgreSQL integration preflight failed; no integration test SQL was run."
        ) from None

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def postgres_records(postgres_engine: Engine) -> IntegrationRecords:
    """Create and later remove only this test's uniquely identified records."""
    suffix = uuid.uuid4().hex
    with Session(postgres_engine, expire_on_commit=False) as session:
        department = Department(department_name=f"pg-it-dept-{suffix}")
        session.add(department)
        session.flush()
        designation = Designation(
            designation_name=f"pg-it-title-{suffix}", department_id=department.department_id
        )
        session.add(designation)
        session.flush()
        employee = Employee(
            employee_code=f"PGIT-{suffix[:20]}",
            first_name="PostgreSQL",
            last_name="Integration",
            email=f"pg-it-{suffix}@example.invalid",
            department_id=department.department_id,
            designation_id=designation.designation_id,
            date_of_joining=date(2020, 1, 1),
            employment_type="Full-time",
            employment_status="Active",
        )
        session.add(employee)
        session.flush()
        user = User(
            employee_id=employee.employee_id,
            username=f"pg-it-user-{suffix}",
            password_hash="integration-test-unusable-hash",
            is_active=True,
        )
        leave_type = LeaveType(leave_name=f"pg-it-leave-{suffix}", is_paid=True, is_active=True)
        session.add_all((user, leave_type))
        session.commit()
        records = IntegrationRecords(
            department_id=department.department_id,
            designation_id=designation.designation_id,
            employee_id=employee.employee_id,
            user_id=user.user_id,
            leave_type_id=leave_type.leave_type_id,
            name_suffix=suffix,
        )

    try:
        yield records
    finally:
        # Every predicate uses IDs captured from rows created in this fixture.
        with Session(postgres_engine) as cleanup:
            try:
                cleanup.execute(delete(AuditLog).where(AuditLog.user_id == records.user_id))
                cleanup.execute(
                    delete(LeaveRequest).where(
                        LeaveRequest.employee_id == records.employee_id,
                        LeaveRequest.leave_type_id == records.leave_type_id,
                    )
                )
                cleanup.execute(
                    delete(LeaveBalance).where(
                        LeaveBalance.employee_id == records.employee_id,
                        LeaveBalance.leave_type_id == records.leave_type_id,
                    )
                )
                cleanup.execute(
                    delete(LeaveType).where(LeaveType.leave_type_id == records.leave_type_id)
                )
                cleanup.execute(delete(User).where(User.user_id == records.user_id))
                cleanup.execute(delete(Employee).where(Employee.employee_id == records.employee_id))
                cleanup.execute(
                    delete(Designation).where(Designation.designation_id == records.designation_id)
                )
                cleanup.execute(
                    delete(Department).where(Department.department_id == records.department_id)
                )
                cleanup.commit()
            except BaseException:
                cleanup.rollback()
                raise


def _principal(records: IntegrationRecords) -> AuthenticatedPrincipal:
    # Authorization uses these actor fields; the corresponding user is a test row.
    return AuthenticatedPrincipal(
        user=object(),  # type: ignore[arg-type]
        user_id=records.user_id,
        employee_id=None,
        role_names=frozenset({"CEO"}),
    )


def _request_payload(records: IntegrationRecords, day: int = 1) -> LeaveRequestCreate:
    start = date(2040, 3, day)
    return LeaveRequestCreate(
        employee_id=records.employee_id,
        leave_type_id=records.leave_type_id,
        start_date=start,
        end_date=start,
        requested_days=Decimal("1"),
        reason="PostgreSQL integration test",
    )


def _wait_for_blocker(engine: Engine, waiter_pid: int, blocker_pid: int) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        with engine.connect() as observer:
            blockers = observer.scalar(
                text("SELECT pg_blocking_pids(:pid)"), {"pid": waiter_pid}
            )
        if blocker_pid in (blockers or []):
            return
        time.sleep(0.02)
    raise AssertionError(
        f"PostgreSQL did not report backend {waiter_pid} blocked by backend {blocker_pid}."
    )


def _run_two_workers(
    engine: Engine,
    control: _RaceControl,
    first_operation: Callable[[Session], Any],
    waiting_operation: Callable[[Session], Any],
) -> tuple[_WorkerOutcome, _WorkerOutcome, int, int]:
    """Run two independent service sessions and always release and join them."""
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    outcomes: queue.Queue[tuple[str, _WorkerOutcome]] = queue.Queue()
    pids: dict[str, int] = {}
    threads: list[threading.Thread] = []

    def worker(name: str, operation: Callable[[Session], Any]) -> None:
        session = session_factory()
        try:
            session.begin()
            pids[name] = session.scalar(text("SELECT pg_backend_pid()"))
            outcomes.put((name, _WorkerOutcome(value=operation(session))))
        except BaseException as exc:
            outcomes.put((name, _WorkerOutcome(error=exc)))
        finally:
            try:
                if session.in_transaction():
                    session.rollback()
            finally:
                session.close()

    first = threading.Thread(
        target=worker, args=("first", first_operation), daemon=True, name="pg-lock-holder"
    )
    threads.append(first)
    first.start()
    try:
        assert control.acquired.wait(_WAIT_SECONDS), "Lock holder did not acquire its row lock."
        first_pid = pids["first"]
        second = threading.Thread(
            target=worker, args=("waiter", waiting_operation), daemon=True, name="pg-lock-waiter"
        )
        threads.append(second)
        second.start()
        assert control.waiter_at_lock.wait(_WAIT_SECONDS), "Competing worker did not reach its lock call."
        waiter_deadline = time.monotonic() + _WAIT_SECONDS
        while "waiter" not in pids and time.monotonic() < waiter_deadline:
            time.sleep(0.01)
        assert "waiter" in pids, "Competing worker did not report its PostgreSQL backend PID."
        waiter_pid = pids["waiter"]
        assert waiter_pid != first_pid, "Concurrent workers unexpectedly shared a connection."
        _wait_for_blocker(engine, waiter_pid, first_pid)
    finally:
        control.release.set()
        for thread in threads:
            thread.join(_WORKER_JOIN_SECONDS)
        if any(thread.is_alive() for thread in threads):
            raise AssertionError("A PostgreSQL integration worker did not exit within its timeout.")

    collected = dict(outcomes.get(timeout=1) for _ in threads)
    return collected["first"], collected["waiter"], pids["first"], pids["waiter"]


def _count_requests(session: Session, records: IntegrationRecords) -> int:
    return session.scalar(
        select(func.count()).select_from(LeaveRequest).where(
            LeaveRequest.employee_id == records.employee_id,
            LeaveRequest.leave_type_id == records.leave_type_id,
        )
    )


def _count_audits(session: Session, records: IntegrationRecords, action: str) -> int:
    return session.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.user_id == records.user_id,
            AuditLog.action == action,
        )
    )


def test_request_lock_blocks_paid_update_then_history_rejects_it(
    postgres_engine: Engine, postgres_records: IntegrationRecords, monkeypatch: pytest.MonkeyPatch
) -> None:
    control = _RaceControl()
    original_lock = LeaveRequestRepository.leave_type

    def request_lock_and_hold(
        self: LeaveRequestRepository, leave_type_id: int, *, lock: bool = False
    ):
        row = original_lock(self, leave_type_id, lock=lock)
        if lock:
            control.acquired.set()
            if not control.release.wait(_WAIT_SECONDS):
                raise TimeoutError("Request lock holder was not released in time.")
        return row

    original_type_get = LeaveTypeRepository.get

    def paid_update_waits(
        self: LeaveTypeRepository,
        leave_type_id: int,
        *,
        active_only: bool = False,
        lock: bool = False,
    ):
        if lock:
            control.waiter_at_lock.set()
        return original_type_get(self, leave_type_id, active_only=active_only, lock=lock)

    monkeypatch.setattr(LeaveRequestRepository, "leave_type", request_lock_and_hold)
    monkeypatch.setattr(LeaveTypeRepository, "get", paid_update_waits)

    def create_request(session: Session):
        return LeaveRequestService(session).create(
            _request_payload(postgres_records), _principal(postgres_records)
        )

    def update_paid(session: Session):
        item = LeaveTypeService(session).update(
            postgres_records.leave_type_id,
            LeaveTypeUpdate(is_paid=False),
            _principal(postgres_records),
        )
        return {"is_paid": item.is_paid}

    request_outcome, update_outcome, first_pid, waiter_pid = _run_two_workers(
        postgres_engine, control, create_request, update_paid
    )
    assert first_pid != waiter_pid
    assert request_outcome.error is None
    assert update_outcome.error is not None
    assert isinstance(update_outcome.error, LeaveTypeHistoryConflict)
    assert request_outcome.value["leave_type_id"] == postgres_records.leave_type_id

    with Session(postgres_engine) as fresh:
        kind = fresh.get(LeaveType, postgres_records.leave_type_id)
        assert kind is not None and kind.is_paid is True
        assert _count_requests(fresh, postgres_records) == 1
        assert _count_audits(fresh, postgres_records, "LEAVE_REQUEST_CREATED") == 1
        assert _count_audits(fresh, postgres_records, "LEAVE_TYPE_UPDATED") == 0


def test_paid_update_lock_blocks_request_and_request_sees_updated_classification(
    postgres_engine: Engine, postgres_records: IntegrationRecords, monkeypatch: pytest.MonkeyPatch
) -> None:
    control = _RaceControl()
    observed_paid: queue.Queue[bool] = queue.Queue()
    original_type_get = LeaveTypeRepository.get

    def paid_update_lock_and_hold(
        self: LeaveTypeRepository,
        leave_type_id: int,
        *,
        active_only: bool = False,
        lock: bool = False,
    ):
        row = original_type_get(self, leave_type_id, active_only=active_only, lock=lock)
        if lock:
            control.acquired.set()
            if not control.release.wait(_WAIT_SECONDS):
                raise TimeoutError("Paid update lock holder was not released in time.")
        return row

    original_request_lock = LeaveRequestRepository.leave_type

    def request_waits(
        self: LeaveRequestRepository, leave_type_id: int, *, lock: bool = False
    ):
        if lock:
            control.waiter_at_lock.set()
        row = original_request_lock(self, leave_type_id, lock=lock)
        if lock and row is not None:
            observed_paid.put(row.is_paid)
        return row

    monkeypatch.setattr(LeaveTypeRepository, "get", paid_update_lock_and_hold)
    monkeypatch.setattr(LeaveRequestRepository, "leave_type", request_waits)

    def update_paid(session: Session):
        item = LeaveTypeService(session).update(
            postgres_records.leave_type_id,
            LeaveTypeUpdate(is_paid=False),
            _principal(postgres_records),
        )
        return item.is_paid

    def create_request(session: Session):
        return LeaveRequestService(session).create(
            _request_payload(postgres_records), _principal(postgres_records)
        )

    update_outcome, request_outcome, first_pid, waiter_pid = _run_two_workers(
        postgres_engine, control, update_paid, create_request
    )
    assert first_pid != waiter_pid
    assert update_outcome.error is None
    assert update_outcome.value is False
    assert request_outcome.error is None
    assert observed_paid.get(timeout=1) is False
    assert request_outcome.value["leave_type_id"] == postgres_records.leave_type_id

    with Session(postgres_engine) as fresh:
        kind = fresh.get(LeaveType, postgres_records.leave_type_id)
        assert kind is not None and kind.is_paid is False
        assert _count_requests(fresh, postgres_records) == 1
        assert _count_audits(fresh, postgres_records, "LEAVE_TYPE_UPDATED") == 1
        assert _count_audits(fresh, postgres_records, "LEAVE_REQUEST_CREATED") == 1
        with pytest.raises(LeaveTypeHistoryConflict):
            LeaveTypeService(fresh).update(
                postgres_records.leave_type_id,
                LeaveTypeUpdate(is_paid=True),
                _principal(postgres_records),
            )


def test_deactivation_lock_blocks_request_and_request_sees_inactive_type(
    postgres_engine: Engine, postgres_records: IntegrationRecords, monkeypatch: pytest.MonkeyPatch
) -> None:
    control = _RaceControl()
    original_type_get = LeaveTypeRepository.get

    def deactivation_lock_and_hold(
        self: LeaveTypeRepository,
        leave_type_id: int,
        *,
        active_only: bool = False,
        lock: bool = False,
    ):
        row = original_type_get(self, leave_type_id, active_only=active_only, lock=lock)
        if lock:
            control.acquired.set()
            if not control.release.wait(_WAIT_SECONDS):
                raise TimeoutError("Deactivation lock holder was not released in time.")
        return row

    original_request_lock = LeaveRequestRepository.leave_type

    def request_waits(
        self: LeaveRequestRepository, leave_type_id: int, *, lock: bool = False
    ):
        if lock:
            control.waiter_at_lock.set()
        return original_request_lock(self, leave_type_id, lock=lock)

    monkeypatch.setattr(LeaveTypeRepository, "get", deactivation_lock_and_hold)
    monkeypatch.setattr(LeaveRequestRepository, "leave_type", request_waits)

    def deactivate(session: Session):
        item = LeaveTypeService(session).deactivate(
            postgres_records.leave_type_id, _principal(postgres_records)
        )
        return {"is_active": item.is_active}

    def create_request(session: Session):
        return LeaveRequestService(session).create(
            _request_payload(postgres_records), _principal(postgres_records)
        )

    deactivate_outcome, request_outcome, first_pid, waiter_pid = _run_two_workers(
        postgres_engine, control, deactivate, create_request
    )
    assert first_pid != waiter_pid
    assert deactivate_outcome.error is None
    assert deactivate_outcome.value["is_active"] is False
    assert request_outcome.error is not None
    assert isinstance(request_outcome.error, InactiveLeaveType)

    with Session(postgres_engine) as fresh:
        kind = fresh.get(LeaveType, postgres_records.leave_type_id)
        assert kind is not None and kind.is_active is False
        assert _count_requests(fresh, postgres_records) == 0
        assert _count_audits(fresh, postgres_records, "LEAVE_TYPE_DEACTIVATED") == 1
        assert _count_audits(fresh, postgres_records, "LEAVE_REQUEST_CREATED") == 0


def test_postgres_audit_constraint_failures_roll_back_leave_mutations(
    postgres_engine: Engine,
    postgres_records: IntegrationRecords,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal(postgres_records)

    def add_invalid_audit(repository: Any, audit: AuditLog) -> None:
        # PostgreSQL enforces audit_logs.action NOT NULL at flush/commit time.
        audit.action = None  # type: ignore[assignment]
        repository.session.add(audit)

    with monkeypatch.context() as patch:
        patch.setattr(LeaveTypeRepository, "add_audit", add_invalid_audit)
        with Session(postgres_engine) as session:
            with pytest.raises(LeaveTypePersistenceError):
                LeaveTypeService(session).update(
                    postgres_records.leave_type_id,
                    LeaveTypeUpdate(leave_name=f"pg-it-changed-{postgres_records.name_suffix}"),
                    principal,
                )
    with Session(postgres_engine) as fresh:
        kind = fresh.get(LeaveType, postgres_records.leave_type_id)
        assert kind is not None
        assert kind.leave_name == f"pg-it-leave-{postgres_records.name_suffix}"
        assert _count_audits(fresh, postgres_records, "LEAVE_TYPE_UPDATED") == 0

    with monkeypatch.context() as patch:
        patch.setattr(LeaveRequestRepository, "add_audit", add_invalid_audit)
        with Session(postgres_engine) as session:
            with pytest.raises(LeaveRequestPersistenceError):
                LeaveRequestService(session).create(
                    _request_payload(postgres_records, day=2), principal
                )
    with Session(postgres_engine) as fresh:
        assert _count_requests(fresh, postgres_records) == 0
        assert _count_audits(fresh, postgres_records, "LEAVE_REQUEST_CREATED") == 0

    with Session(postgres_engine) as setup:
        balance = LeaveBalance(
            employee_id=postgres_records.employee_id,
            leave_type_id=postgres_records.leave_type_id,
            calendar_year=2040,
            allocated_days=Decimal("10.00"),
            carried_forward_days=Decimal("0.00"),
            used_days=Decimal("0.00"),
        )
        pending = LeaveRequest(
            employee_id=postgres_records.employee_id,
            leave_type_id=postgres_records.leave_type_id,
            start_date=date(2040, 3, 3),
            end_date=date(2040, 3, 3),
            requested_days=Decimal("1.00"),
            reason="PostgreSQL approval rollback test",
            status="Pending",
        )
        setup.add_all((balance, pending))
        setup.commit()
        balance_id = balance.balance_id
        request_id = pending.leave_request_id

    with monkeypatch.context() as patch:
        patch.setattr(LeaveBalanceRepository, "add_audit", add_invalid_audit)
        with Session(postgres_engine) as session:
            with pytest.raises(LeaveBalancePersistenceError):
                LeaveBalanceService(session).update(
                    balance_id, LeaveBalanceUpdate(allocated_days=Decimal("20.00")), principal
                )
    with Session(postgres_engine) as fresh:
        balance = fresh.get(LeaveBalance, balance_id)
        assert balance is not None and balance.allocated_days == Decimal("10.00")
        assert _count_audits(fresh, postgres_records, "LEAVE_BALANCE_UPDATED") == 0

    with monkeypatch.context() as patch:
        patch.setattr(LeaveRequestRepository, "add_audit", add_invalid_audit)
        with Session(postgres_engine) as session:
            with pytest.raises(LeaveRequestPersistenceError):
                LeaveRequestService(session).approve(request_id, principal)
    with Session(postgres_engine) as fresh:
        pending_after = fresh.get(LeaveRequest, request_id)
        balance_after = fresh.get(LeaveBalance, balance_id)
        assert pending_after is not None and pending_after.status == "Pending"
        assert balance_after is not None and balance_after.used_days == Decimal("0.00")
        assert _count_audits(fresh, postgres_records, "LEAVE_REQUEST_APPROVED") == 0
