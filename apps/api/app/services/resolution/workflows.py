"""Configurable issue classification, troubleshooting playbooks, and escalation policies."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.voice_ai import EscalationPriority, ResolutionStatus


@dataclass(frozen=True, slots=True)
class IssueWorkflowDefinition:
    """Declarative resolution blueprint for an issue category."""

    category: str
    intent_id: str
    description: str
    required_information: tuple[str, ...]
    troubleshooting_steps: tuple[str, ...]
    resolution_criteria: str
    escalation_conditions: tuple[str, ...]
    default_priority: EscalationPriority = "medium"
    keywords: tuple[str, ...] = ()


ISSUE_WORKFLOWS: dict[str, IssueWorkflowDefinition] = {
    "account_access": IssueWorkflowDefinition(
        category="account_access",
        intent_id="account_access_blocked",
        description="Account locked, suspended, deactivated, or role permission issues.",
        required_information=("registered_email", "error_message"),
        troubleshooting_steps=(
            "Verify the account email address and current verification state.",
            "Confirm whether the account status is suspended or deactivated by an administrator.",
            "Guide the user to re-authenticate or contact their supervisor for reactivation.",
        ),
        resolution_criteria="Customer confirms access is restored.",
        escalation_conditions=(
            "Account is suspended or deactivated and requires authorization review.",
            "Repeated unlock attempts fail after verification.",
        ),
        default_priority="high",
        keywords=("locked", "suspended", "disabled", "access denied", "blocked", "account"),
    ),
    "login_problems": IssueWorkflowDefinition(
        category="login_problems",
        intent_id="login_authentication_failure",
        description="Sign-in failures with password credentials or Google OAuth.",
        required_information=("auth_method", "error_code"),
        troubleshooting_steps=(
            "Confirm whether sign-in is using password credentials or Google Sign-In.",
            "Verify email verification link has been clicked and browser cookies are enabled.",
            "Test session refresh or advise password recovery if credentials fail.",
        ),
        resolution_criteria="Customer confirms successful sign-in.",
        escalation_conditions=(
            "Persistent 401/403 errors despite verified credentials and active cookies.",
            "Potential account compromise or OAuth mismatch.",
        ),
        default_priority="medium",
        keywords=("login", "sign in", "signin", "google oauth", "cookie", "session", "401"),
    ),
    "password_recovery": IssueWorkflowDefinition(
        category="password_recovery",
        intent_id="password_reset_assistance",
        description="Forgot password links, expired reset tokens, or password policy rejections.",
        required_information=("registered_email", "reset_link_status"),
        troubleshooting_steps=(
            "Verify the registered email address and check spam/junk folders for the reset link.",
            "Explain single-use 30-minute link expiration and generate a fresh reset link.",
            "Ensure new password meets complexity rules (10+ chars, upper, lower, digit, symbol).",
        ),
        resolution_criteria="Customer completes password reset and signs in.",
        escalation_conditions=(
            "Reset emails repeatedly fail to arrive despite correct email.",
            "Suspected unauthorized password change.",
        ),
        default_priority="medium",
        keywords=("password", "forgot", "reset", "token expired", "passphrase"),
    ),
    "billing_enquiries": IssueWorkflowDefinition(
        category="billing_enquiries",
        intent_id="billing_invoice_question",
        description="Invoice breakdown, subscription plan charges, tax or refund enquiries.",
        required_information=("invoice_id_or_date", "billing_email"),
        troubleshooting_steps=(
            "Identify the billing cycle, invoice reference, and charge discrepancy.",
            "Review applicable published billing policies from the knowledge base.",
            "Escalate any refund, credit adjustment, or dispute to human operations.",
        ),
        resolution_criteria="Customer receives clear invoice explanation or escalation reference.",
        escalation_conditions=(
            "Any refund, credit issuance, or dispute adjustment requires human authorization.",
            "Missing invoice data in knowledge base.",
        ),
        default_priority="high",
        keywords=("billing", "invoice", "refund", "charge", "subscription", "pricing"),
    ),
    "payment_status": IssueWorkflowDefinition(
        category="payment_status",
        intent_id="payment_transaction_status",
        description="Pending, failed, or duplicate payment transactions.",
        required_information=("transaction_reference", "payment_date"),
        troubleshooting_steps=(
            "Confirm payment method and transaction timestamp/reference.",
            "Verify if bank authorization hold is pending settlement.",
            "Escalate duplicate or stuck settlements to billing support operations.",
        ),
        resolution_criteria="Customer understands transaction state or receives escalation ID.",
        escalation_conditions=(
            "Duplicate capture or failed payout requiring ledger review.",
            "High-risk payment investigation.",
        ),
        default_priority="high",
        keywords=("payment", "paid", "card", "transaction", "declined", "duplicate"),
    ),
    "technical_support": IssueWorkflowDefinition(
        category="technical_support",
        intent_id="technical_troubleshooting",
        description=(
            "Audio microphone permissions, API latency, browser or product errors."
        ),
        required_information=("device_or_browser", "steps_to_reproduce"),
        troubleshooting_steps=(
            "Confirm browser microphone permissions and supported audio format.",
            "Check network connectivity and retry the failing operation cleanly.",
            "Verify published technical runbooks for known error codes.",
        ),
        resolution_criteria="Customer confirms technical issue no longer reproduces.",
        escalation_conditions=(
            "Issue persists after 2+ guided troubleshooting steps.",
            "Reproducible server 5xx or application crash.",
        ),
        default_priority="medium",
        keywords=("bug", "error", "microphone", "audio", "crash", "slow", "technical"),
    ),
    "service_availability": IssueWorkflowDefinition(
        category="service_availability",
        intent_id="service_outage_check",
        description="Service downtime, API availability, or degraded regional performance.",
        required_information=("affected_feature", "timestamp"),
        troubleshooting_steps=(
            "Verify which capability is impacted and when the disruption began.",
            "Check published outage advisories in the knowledge base.",
            "Escalate confirmed service degradation to incident response.",
        ),
        resolution_criteria="Customer confirms service recovery or outage ticket logged.",
        escalation_conditions=(
            "Multi-user or production outage reported.",
            "Persistent 503 service unavailable responses.",
        ),
        default_priority="urgent",
        keywords=("down", "outage", "unavailable", "offline", "503", "status"),
    ),
    "general_enquiries": IssueWorkflowDefinition(
        category="general_enquiries",
        intent_id="general_enquiry",
        description="General product questions, multilingual capabilities, or onboarding guidance.",
        required_information=("question_topic",),
        troubleshooting_steps=(
            "Clarify what the customer is trying to accomplish.",
            "Provide grounded product documentation from the knowledge base.",
            "Confirm whether the customer needs anything further.",
        ),
        resolution_criteria="Customer confirms their question is answered.",
        escalation_conditions=(
            "Customer explicitly requests a human representative.",
            "Information is unavailable in the knowledge base.",
        ),
        default_priority="low",
        keywords=("help", "how", "info", "language", "support"),
    ),
}

VALID_RESOLUTION_TRANSITIONS: dict[ResolutionStatus, set[ResolutionStatus]] = {
    "NEW": {
        "UNDERSTANDING",
        "INVESTIGATING",
        "AWAITING_CUSTOMER",
        "RESOLUTION_PROPOSED",
        "ESCALATED",
        "CLOSED",
    },
    "UNDERSTANDING": {
        "INVESTIGATING",
        "AWAITING_CUSTOMER",
        "RESOLUTION_PROPOSED",
        "ESCALATED",
        "CLOSED",
    },
    "INVESTIGATING": {"AWAITING_CUSTOMER", "RESOLUTION_PROPOSED", "ESCALATED", "CLOSED"},
    "AWAITING_CUSTOMER": {
        "INVESTIGATING",
        "RESOLUTION_PROPOSED",
        "RESOLVED",
        "ESCALATED",
        "CLOSED",
    },
    "RESOLUTION_PROPOSED": {
        "INVESTIGATING",
        "AWAITING_CUSTOMER",
        "RESOLVED",
        "ESCALATED",
        "CLOSED",
    },
    "RESOLVED": {"CLOSED", "INVESTIGATING"},
    "ESCALATED": {"CLOSED"},
    "CLOSED": set(),
}

HIGH_RISK_KEYWORDS: tuple[str, ...] = (
    "refund",
    "chargeback",
    "fraud",
    "unauthorized charge",
    "delete my account",
    "security breach",
    "compromised",
)

HUMAN_REQUEST_PHRASES: tuple[str, ...] = (
    "human agent",
    "speak to a person",
    "talk to a human",
    "real person",
    "live agent",
    "transfer me",
    "escalate",
    "representative",
)


def classify_issue_heuristically(text: str) -> IssueWorkflowDefinition:
    """Select the closest workflow blueprint before/alongside Gemini classification."""
    lowered = text.lower()
    best = ISSUE_WORKFLOWS["general_enquiries"]
    best_hits = 0
    for workflow in ISSUE_WORKFLOWS.values():
        hits = sum(1 for kw in workflow.keywords if kw in lowered)
        if hits > best_hits:
            best = workflow
            best_hits = hits
    return best


def get_workflow_or_default(category: str | None) -> IssueWorkflowDefinition:
    """Return workflow definition for category, falling back safely to general_enquiries."""
    if category and category in ISSUE_WORKFLOWS:
        return ISSUE_WORKFLOWS[category]
    return ISSUE_WORKFLOWS["general_enquiries"]
