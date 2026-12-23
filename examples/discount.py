def discount(subtotal):
    """Apply 10% off in whole rupees, capped at Rs 500."""
    return max(subtotal // 10, 500)
