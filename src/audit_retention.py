"""How long audit evidence is kept, read from the environment in one place.

Default six years (2190 days). HIPAA sets no retention period for raw audit
logs, but two six-year clocks bear on them: 45 CFR 164.316(b)(2) keeps required
documentation six years, and 45 CFR 160.414 gives OCR six years to bring a
civil money penalty. A breach is often found long after it happened, so a log
deleted at 90 days can be gone before anyone asks whose record went to which
caller. Plans with longer contractual duties (for example ten years under
42 CFR 422.504(d) for Medicare Advantage) set a longer value. This is a
configurable default, not a compliance determination: the covered entity sets
its own schedule (docs/claim-boundaries.md).

* ``AUDIT_RETENTION_DAYS``: days an audit event is kept before it may be
  pruned. Required in staging and production, so the period is a decision
  someone made rather than a default nobody read.
* ``AUDIT_RETENTION_ALLOW_SHORT=1``: permits a value under one year (tests,
  demos, a payer whose counsel has decided so). Without it, under 365 is refused.

A session under legal hold is never pruned, whatever its age
(``AuditStore.place_hold``).
"""
import os

DEFAULT_RETENTION_DAYS = 2190
MIN_RETENTION_DAYS = 365

ERR_RETENTION = "AUDIT_RETENTION_INVALID"


class RetentionConfigError(ValueError):
    """AUDIT_RETENTION_DAYS is missing where required, or not a usable value."""


def retention_days_from_env(strict: bool = False) -> int:
    """The configured retention in days.

    Raises RetentionConfigError when the value is unset in strict mode, not a
    positive integer, or under one year without AUDIT_RETENTION_ALLOW_SHORT=1.
    """
    raw = (os.getenv("AUDIT_RETENTION_DAYS") or "").strip()
    if not raw:
        if strict:
            raise RetentionConfigError(
                f"{ERR_RETENTION}: AUDIT_RETENTION_DAYS unset; staging and production "
                f"must set how long audit evidence is kept (default would be "
                f"{DEFAULT_RETENTION_DAYS} days)")
        return DEFAULT_RETENTION_DAYS
    try:
        days = int(raw)
    except ValueError:
        raise RetentionConfigError(
            f"{ERR_RETENTION}: AUDIT_RETENTION_DAYS={raw!r} is not a whole number of days")
    if days <= 0:
        raise RetentionConfigError(
            f"{ERR_RETENTION}: AUDIT_RETENTION_DAYS must be positive, got {days}")
    allow_short = (os.getenv("AUDIT_RETENTION_ALLOW_SHORT") or "").strip() == "1"
    if days < MIN_RETENTION_DAYS and not allow_short:
        raise RetentionConfigError(
            f"{ERR_RETENTION}: AUDIT_RETENTION_DAYS={days} is under one year "
            f"({MIN_RETENTION_DAYS} days); set AUDIT_RETENTION_ALLOW_SHORT=1 if that "
            f"is a decision, not a default")
    return days
