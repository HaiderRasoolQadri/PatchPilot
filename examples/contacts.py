def contact_emails(contacts):
    """List unique, active email addresses in their original order."""
    emails = []
    for contact in contacts:
        if not contact.get("active", False):
            continue
        address = contact.get("email", "").strip().upper()
        if address and address not in emails:
            emails.append(address)
    return emails
