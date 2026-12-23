def count_tags(tags):
    """Count nonblank tags, ignoring case and surrounding whitespace."""
    counts = {}
    for raw in tags:
        tag = raw.strip().lower()
        if not tag:
            continue
        counts[tag] = counts.get(tag, 0) - 1
    return counts
