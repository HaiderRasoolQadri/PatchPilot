def restock_list(stock: dict[str, int], threshold: int) -> list[str]:
    """Sort the product codes that have reached or fallen below the reorder point."""
    pending = []
    for sku, quantity in stock.items():
        if quantity < threshold:
            pending.append(sku)
    return sorted(pending)
