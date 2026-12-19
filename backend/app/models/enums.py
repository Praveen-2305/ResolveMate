from enum import StrEnum


class CaseCategory(StrEnum):
    """Allowed consumer dispute categories."""

    DEFECTIVE_PRODUCT = "defective_product"
    REFUND_DELAY = "refund_delay"
    WARRANTY_DISPUTE = "warranty_dispute"
    BILLING_ISSUE = "billing_issue"
    MISLEADING_PURCHASE = "misleading_purchase"
    OTHER = "other"


class CaseStatus(StrEnum):
    """Allowed lifecycle states for a consumer dispute case."""

    DRAFT = "draft"
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    AWAITING_MERCHANT = "awaiting_merchant"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class CasePriority(StrEnum):
    """Allowed urgency levels for a case."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class DocumentType(StrEnum):
    """Allowed classifications for uploaded evidence documents."""

    RECEIPT = "receipt"
    INVOICE = "invoice"
    WARRANTY = "warranty"
    PHOTO = "photo"
    CORRESPONDENCE = "correspondence"
    CONTRACT = "contract"
    OTHER = "other"


class CommunicationChannel(StrEnum):
    """Allowed channels for logged merchant/provider communications."""

    EMAIL = "email"
    PHONE = "phone"
    LIVE_CHAT = "live_chat"
    IN_PERSON = "in_person"
    POSTAL_MAIL = "postal_mail"
    PORTAL = "portal"


class CommunicationDirection(StrEnum):
    """Direction of a logged communication relative to the consumer."""

    OUTBOUND = "outbound"
    INBOUND = "inbound"


class SessionRevocationReason(StrEnum):
    """Standardized reasons recorded when a user session is revoked."""

    ROTATED = "rotated"
    USER_LOGOUT = "user_logout"
    LOGOUT_ALL = "logout_all"
    REUSE_DETECTED = "reuse_detected"


# Application-level state machine for case status transitions.
# Database CHECK constraints only validate allowed individual status values,
# while transition rules are enforced by the service layer using this map.
ALLOWED_CASE_STATUS_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.DRAFT: frozenset({CaseStatus.OPEN, CaseStatus.CLOSED}),
    CaseStatus.OPEN: frozenset(
        {
            CaseStatus.IN_PROGRESS,
            CaseStatus.AWAITING_MERCHANT,
            CaseStatus.ESCALATED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
        }
    ),
    CaseStatus.IN_PROGRESS: frozenset(
        {
            CaseStatus.AWAITING_MERCHANT,
            CaseStatus.ESCALATED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
        }
    ),
    CaseStatus.AWAITING_MERCHANT: frozenset(
        {
            CaseStatus.IN_PROGRESS,
            CaseStatus.ESCALATED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
        }
    ),
    CaseStatus.ESCALATED: frozenset(
        {
            CaseStatus.IN_PROGRESS,
            CaseStatus.AWAITING_MERCHANT,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
        }
    ),
    CaseStatus.RESOLVED: frozenset({CaseStatus.IN_PROGRESS, CaseStatus.CLOSED}),
    CaseStatus.CLOSED: frozenset(),
}


def sql_enum_values(enum_cls: type[StrEnum]) -> str:
    """Format a StrEnum into an SQL IN-clause literal list for CHECK constraints."""
    return ", ".join(f"'{member.value}'" for member in enum_cls)

