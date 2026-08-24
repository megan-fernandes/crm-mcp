from week_4_5_mcp.mcp.instance import mcp


@mcp.prompt()
def investigate_customer(customer_id: str) -> str:
    """Guide a read-only investigation of one customer and their orders."""
    return f"""Investigate customer {customer_id} without making any changes.

1. Read the resource crm://customers/{customer_id} to load the customer record.
2. Call search_orders(customer_id="{customer_id}") to find their related orders.
3. Call get_connector_capabilities for the customer's source to understand what actions are
   even possible for this connector.
4. Summarize the customer's current status, order history, and account health in plain language.
5. Identify any risks worth flagging (e.g. failed orders, an inactive status, a connector that
   cannot support common operations for this source).
6. Do not call update_customer, preview_order_cancellation, or any other write tool during this
   investigation -- it is read-only."""


@mcp.prompt()
def safe_cancel_order(order_id: str) -> str:
    """Guide the full safe-write flow for cancelling an order, ending only on explicit confirmation."""
    return f"""Help the user cancel order {order_id} using the safe-write workflow. Never skip a step.

1. Read the resource crm://orders/{order_id} to see the order's current state.
2. Call get_connector_capabilities for that order's source and check whether order.cancel is
   supported. If it is not, tell the user cancellation is not possible for this source and stop.
3. Call preview_order_cancellation(order_id="{order_id}", reason=<the user's stated reason>).
   This does NOT cancel the order -- it only proposes the change and returns an operation_id.
4. Present the preview to the user in full, including the blast radius and whether the order is
   currently cancellable.
5. Wait for the user to explicitly confirm they want to proceed. Do not treat vague agreement,
   enthusiasm, or "yes" alone as sufficient -- you specifically need the literal word CONFIRM.
6. Only once the user has typed exactly CONFIRM, call
   confirm_order_cancellation(operation_id=<the operation_id from step 3>, confirmation_text="CONFIRM").
7. Report the result to the user, including the operation's final status.

Never call confirm_order_cancellation before the user has given that exact confirmation."""


@mcp.prompt()
def investigate_connector_incident(source: str) -> str:
    """Guide a read-only investigation of a connector's reliability state."""
    return f"""Investigate whether connector "{source}" is experiencing an incident. Do not modify
connector state as part of this investigation (do not call reset_connector_state).

1. Read the resource crm://connectors/{source}/health for rate-limit state, consecutive
   failures, and the last recorded error.
2. Read the resource crm://connectors/{source}/capabilities to see what this connector
   currently supports.
3. Call get_rate_limit_state(source="{source}") for the live rate-limit counters.
4. If there is a target_id or operation you suspect is related, call get_audit_log to see recent
   activity for it.
5. Based on consecutive_failures, last_error, and remaining rate-limit budget, assess whether
   this looks like a rate-limit exhaustion, a repeated upstream failure, or a healthy connector.
6. Recommend next steps to a human operator (e.g. "wait for rate limit reset", "investigate
   upstream", "escalate") -- do not take remediating action yourself."""


@mcp.prompt()
def review_bulk_change(source: str, current_status: str, new_status: str) -> str:
    """Guide a full blast-radius review of a proposed bulk customer status change."""
    return f"""Review a proposed bulk change for source "{source}": all customers with status
"{current_status}" would move to "{new_status}". Never perform the change yourself -- there is
no tool to execute a bulk change in this system, only to preview one.

1. Call bulk_update_customer_status_preview(source="{source}", current_status="{current_status}",
   new_status="{new_status}", reason=<why this change is being considered>).
2. Report records_matched, records_affected, and which sources are affected.
3. Explain the risk level (low, elevated, or blocked) in plain language.
4. If risk is "blocked", clearly state the change cannot proceed automatically and explain why
   (the record count exceeds the safe automatic-mutation threshold) -- do not suggest a workaround.
5. If risk is "elevated", note that this would require explicit confirmation in a real write path.
6. If risk is "low", you may say the change would be safe to proceed with, but still do not
   attempt to execute it -- no such tool exists.
7. Never skip step 1. Do not estimate or guess the blast radius yourself."""
