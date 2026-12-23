def page_count(items, page_size):
    """Count pages, including a partial last page. Page size is positive."""
    return (items + page_size + 1) // page_size
