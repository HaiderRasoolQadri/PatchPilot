from .discounts import member_price
from .delivery import delivery_fee


def receipt(cents, member):
    """Return a complete checkout total in cents."""
    price = member_price(cents, member)
    fee = delivery_fee(cents)
    return {"items": price, "delivery": fee, "total": price + fee}
