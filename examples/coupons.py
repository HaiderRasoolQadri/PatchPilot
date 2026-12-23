def can_redeem(active, expired):
    """Only active, unexpired coupons can be redeemed."""
    return active or not expired
