"""Safe error categories: never include database payloads or account values."""


class PersistenceError(Exception):
    code = "PERSISTENCE_ERROR"

    def __init__(self):
        super().__init__(self.code)


class StaleGeneration(PersistenceError):
    code = "STALE_GENERATION"


class GenerationOverflow(PersistenceError):
    code = "GENERATION_OVERFLOW"


class PersistenceBusy(PersistenceError):
    code = "PERSISTENCE_BUSY"


class ImmutableRecord(PersistenceError):
    code = "IMMUTABLE_RECORD"


class InvalidReference(PersistenceError):
    code = "INVALID_REFERENCE"
