from week_4_5_mcp.mcp_schemas import BlastRadiusResult, Risk

LOW_RISK_MAX_RECORDS = 10
HIGH_RISK_MAX_RECORDS = 100


def assess(records_matched: int, sources_affected: list[str], records_affected: int | None = None) -> BlastRadiusResult:
    """`records_affected` (post any caller-supplied `limit`) drives risk tiering; defaults to
    `records_matched` when there is no limit to apply."""
    affected = records_matched if records_affected is None else records_affected

    if affected <= LOW_RISK_MAX_RECORDS:
        risk: Risk = "low"
        confirmation_required = False
        blocked = False
    elif affected <= HIGH_RISK_MAX_RECORDS:
        risk = "elevated"
        confirmation_required = True
        blocked = False
    else:
        risk = "blocked"
        confirmation_required = True
        blocked = True

    return BlastRadiusResult(
        records_matched=records_matched,
        records_affected=0 if blocked else affected,
        sources_affected=sources_affected,
        risk=risk,
        confirmation_required=confirmation_required,
        blocked=blocked,
    )
