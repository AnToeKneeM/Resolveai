"""Database tables.

Rules that must never be broken are database constraints, so they hold even if
application code (or the agent) has a bug. Permission checks, such as "only a
technician may approve", belong to the policy gate in Phase 3.
"""
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    DDL,
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    TypeDecorator,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """SQLite drops time zones, so store UTC and restore the zone on read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime: use a timezone-aware value")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value else None


class Role(StrEnum):
    EMPLOYEE = "employee"
    TECHNICIAN = "technician"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"
    DISABLED = "disabled"


class LockReason(StrEnum):
    FAILED_LOGINS = "failed_logins"
    SECURITY_HOLD = "security_hold"  # suspected compromise: escalate


class DeviceStatus(StrEnum):
    IN_USE = "in_use"
    IN_REPAIR = "in_repair"
    RETIRED = "retired"


class ServiceState(StrEnum):
    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    OUTAGE = "outage"


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    ESCALATED = "escalated"
    RESOLVED = "resolved"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Category(StrEnum):
    ACCESS = "access"
    HARDWARE = "hardware"
    SOFTWARE = "software"
    NETWORK = "network"
    SECURITY = "security"


class ApprovalAction(StrEnum):
    UNLOCK_ACCOUNT = "unlock_account"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"


class AuditDecision(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    NEEDS_APPROVAL = "needs_approval"


def enum_column(enum_class: type[StrEnum], **kwargs):
    """Store the enum's value as text, with a CHECK constraint on allowed values."""
    return mapped_column(
        Enum(
            enum_class,
            values_callable=lambda members: [m.value for m in members],
            native_enum=False,
            create_constraint=True,
            name=enum_class.__name__.lower(),
        ),
        **kwargs,
    )


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime}


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    department: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(100))
    role: Mapped[Role] = enum_column(Role, default=Role.EMPLOYEE)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))

    manager: Mapped["Employee | None"] = relationship(remote_side=[id])
    account: Mapped["Account"] = relationship(back_populates="employee")
    devices: Mapped[list["Device"]] = relationship(back_populates="employee")
    tickets: Mapped[list["Ticket"]] = relationship(
        back_populates="requester", foreign_keys="Ticket.requester_id"
    )


class Account(Base):
    """Simulated directory login. Holds no password, not even a hash."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "(status = 'locked') = (lock_reason IS NOT NULL)", name="locked_has_reason"
        ),
        CheckConstraint("failed_logins >= 0", name="failed_logins_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), unique=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    status: Mapped[AccountStatus] = enum_column(AccountStatus, default=AccountStatus.ACTIVE)
    lock_reason: Mapped[LockReason | None] = enum_column(LockReason)
    failed_logins: Mapped[int] = mapped_column(default=0)
    mfa_enabled: Mapped[bool] = mapped_column(default=True)
    password_expires_at: Mapped[datetime]
    last_login_at: Mapped[datetime | None]

    employee: Mapped[Employee] = relationship(back_populates="account")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_tag: Mapped[str] = mapped_column(String(20), unique=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    os: Mapped[str] = mapped_column(String(50))
    status: Mapped[DeviceStatus] = enum_column(DeviceStatus, default=DeviceStatus.IN_USE)
    disk_free_gb: Mapped[int]
    last_seen_at: Mapped[datetime]

    employee: Mapped[Employee | None] = relationship(back_populates="devices")


class Service(Base):
    """A company system and its current health."""

    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    state: Mapped[ServiceState] = enum_column(ServiceState, default=ServiceState.OPERATIONAL)
    message: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[Category] = enum_column(Category)
    body: Mapped[str] = mapped_column(Text)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(
            "(status = 'resolved') = (resolved_at IS NOT NULL)", name="resolved_has_time"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    subject: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)  # untrusted user text
    category: Mapped[Category] = enum_column(Category)
    priority: Mapped[Priority] = enum_column(Priority, default=Priority.MEDIUM)
    status: Mapped[TicketStatus] = enum_column(
        TicketStatus, default=TicketStatus.OPEN, index=True
    )
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    resolved_at: Mapped[datetime | None]

    requester: Mapped[Employee] = relationship(
        back_populates="tickets", foreign_keys=[requester_id]
    )
    assignee: Mapped[Employee | None] = relationship(foreign_keys=[assignee_id])
    notes: Mapped[list["TicketNote"]] = relationship(order_by="TicketNote.id")


class TicketNote(Base):
    """Something added to a ticket after it was opened, such as why it was escalated."""

    __tablename__ = "ticket_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    body: Mapped[str] = mapped_column(Text)  # untrusted, like the description
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    author: Mapped[Employee] = relationship()


class ApprovalRequest(Base):
    """A sensitive action waiting for a human decision."""

    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "(status = 'pending') = (decided_by_id IS NULL)"
            " AND (status = 'pending') = (decided_at IS NULL)",
            name="decision_is_recorded",
        ),
        CheckConstraint("decided_by_id != requested_by_id", name="no_self_approval"),
        # Partial index: many past requests are fine, but only one may be pending.
        Index(
            "one_pending_request_per_account",
            "account_id",
            "action",
            unique=True,
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[ApprovalAction] = enum_column(ApprovalAction)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[ApprovalStatus] = enum_column(ApprovalStatus, default=ApprovalStatus.PENDING)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    decided_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    account: Mapped[Account] = relationship()
    ticket: Mapped[Ticket | None] = relationship()
    requested_by: Mapped[Employee] = relationship(foreign_keys=[requested_by_id])
    decided_by: Mapped[Employee | None] = relationship(foreign_keys=[decided_by_id])


class Conversation(Base):
    """A chat, kept on the server so nobody can send in a forged history."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    # In Claude Messages API format. Append only: assign a new, longer list.
    messages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AuditLog(Base):
    """One row per attempted tool call. Append-only: see the triggers below."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    tool_name: Mapped[str] = mapped_column(String(100))
    arguments: Mapped[dict] = mapped_column(JSON, default=dict)
    decision: Mapped[AuditDecision] = enum_column(AuditDecision)
    detail: Mapped[str] = mapped_column(Text, default="")


for operation in ("UPDATE", "DELETE"):
    event.listen(
        AuditLog.__table__,
        "after_create",
        DDL(
            f"CREATE TRIGGER audit_log_no_{operation.lower()} "
            f"BEFORE {operation} ON audit_log "
            "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        ),
    )
