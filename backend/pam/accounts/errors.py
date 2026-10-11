class ConfirmationError(Exception):
    def __init__(self, code="INVALID_REQUEST", status=400):
        self.code, self.status = code, status
        super().__init__(code)
