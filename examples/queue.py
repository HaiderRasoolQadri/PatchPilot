def first_open(tickets):
    """Find the first ticket whose status is open. Return None if none are open."""
    index = 0
    while index < len(tickets):
        ticket = tickets[index]
        if ticket.get("status", "") != "open":
            return ticket.get("id")
        index += 1
    return None
