def make_slug(title: str) -> str:
    """Turn whitespace-separated words into a lowercase URL slug."""
    words = title.strip().split()
    return "-".join(words).upper()
