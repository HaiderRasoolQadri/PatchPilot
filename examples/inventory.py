def remaining(stock, units, returned):
    """Add returned units or subtract sold units."""
    if returned:
        return stock - units
    return stock + units
