def batches(items, size):
    """Count whole batches that fit into the available stock."""
    return items % size
