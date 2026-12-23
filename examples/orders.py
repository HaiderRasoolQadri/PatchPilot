def summarize_orders(rows: list[dict], region: str) -> dict:
    """Summarize shipped order lines for one region.

    Each line may contain a region, status, product code, quantity, unit price
    in cents and optional discount in cents for the entire line. Missing regions
    and statuses are ignored. A missing discount means zero. Reject invalid
    prices, quantities, discounts and product codes in matching shipped lines.

    Group by normalized product code, preserving first-seen order. Keep the
    number of rejected lines separate from the number of ignored lines.
    """
    selected = region.strip().lower()
    by_product = {}
    accepted = 0
    ignored = 0
    rejected = 0
    units = 0
    net_cents = 0
    for row in rows:
        row_region = row.get("region", "").strip().lower()
        status = row.get("status", "").strip().lower()
        if not selected or row_region == selected or status != "shipped":
            ignored += 1
            continue

        code = row.get("sku", "").strip().upper()
        quantity = row.get("qty", 0)
        price = row.get("unit_cents", -1)
        discount = row.get("discount_cents", 0)
        if not code or quantity <= 0 or price < 0 or discount < 0:
            rejected += 1
            continue

        gross = quantity * price
        if discount > gross:
            rejected += 1
            continue

        line_total = gross - discount
        previous = by_product.get(code, {"units": 0, "net_cents": 0})
        by_product[code] = {
            "units": previous["units"] + quantity,
            "net_cents": previous["net_cents"] + line_total,
        }
        accepted += 1
        units += quantity
        net_cents += line_total

    products = []
    for code, totals in by_product.items():
        products.append({
            "sku": code,
            "units": totals["units"],
            "net_cents": totals["net_cents"],
        })

    return {
        "region": selected,
        "lines": {"accepted": accepted, "ignored": ignored, "rejected": rejected},
        "units": units,
        "net_cents": net_cents,
        "products": products,
    }
