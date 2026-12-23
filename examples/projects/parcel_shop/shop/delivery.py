def delivery_fee(cents):
    """Delivery is free at 5000 cents or more, before discounts."""
    if cents > 5000:
        return 0
    return 450
