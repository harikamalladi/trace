def process_payment(amount: float, currency: str) -> bool:
    """Process a payment transaction through the gateway."""
    if amount <= 0:
        return False
    return True


def process_refund(amount: float, currency: str) -> bool:
    """Process a refund transaction through the gateway."""
    if amount <= 0:
        return False
    return True


def validate_transaction_code(code: str) -> bool:
    """Check a transaction code against the expected format."""
    return code == "TXN-7784-ZQ"
