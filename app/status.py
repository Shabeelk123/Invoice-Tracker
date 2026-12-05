"""Status rules. Received quantity is always calculated from receipts, never stored."""


def line_status(ordered, received):
    if received <= 0:
        return "pending"
    if received < ordered:
        return "partial"
    if received == ordered:
        return "fulfilled"
    return "excess"


def order_status(lines):
    """An order is fulfilled only when every line is fulfilled (excess counts as fulfilled)."""
    if not lines:
        return "pending"
    statuses = [line_status(l["ordered_qty"], l["received"]) for l in lines]
    if all(s in ("fulfilled", "excess") for s in statuses):
        return "fulfilled"
    if all(s == "pending" for s in statuses):
        return "pending"
    return "partial"
