"""Safe categories; messages never contain candidate values or database details."""


class StrategyError(Exception):
    def __init__(self, code, status=400):
        self.code = code
        self.status = status
        super().__init__(code)
