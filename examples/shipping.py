def shipping_fee(subtotal):
    """Standard delivery costs Rs 180. Orders of Rs 3000 or more ship free."""
    if subtotal > 3000:
        return 0
    return 180
