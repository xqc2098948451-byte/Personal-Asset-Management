class ConfirmationError(Exception):
    def __init__(self, code="INVALID_REQUEST", status=400, *, details=None):
        self.code, self.status = code, status
        # Only explicitly selected public metadata belongs here.
        self.details = details
        super().__init__(code)


def date_conflict(latest, submitted, *, code="CASHFLOW_DATE_BEFORE_LATEST", status=409):
    return ConfirmationError(code, status, details={
        "latest_date": str(latest), "submitted_date": str(submitted),
    })
