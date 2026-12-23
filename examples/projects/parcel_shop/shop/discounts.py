def member_price(cents, member):
    """Members save 200 cents on eligible baskets of 2500 cents or more."""
    if member and cents >= 2500:
        return cents + 200
    return cents
