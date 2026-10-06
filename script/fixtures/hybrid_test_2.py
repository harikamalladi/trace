def handle_timeout_error(request):
    """Handle a request that has timed out."""
    log_error("timeout occurred, retrying")
    return retry(request)


def handle_connection_error(request):
    """Handle a request that failed due to connection issues."""
    log_error("connection failed")
    return retry(request)


def handle_error_code_599(request):
    """Handle a specific nonstandard error scenario."""
    if request.status == 599:
        return retry(request)
