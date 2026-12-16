"""Public error codes never contain submitted values."""


class AccessError(Exception):
    def __init__(self, status: int, code: str, retry_after: int = 0, *, persist: bool = False):
        super().__init__(code)
        self.status = status
        self.code = code
        self.retry_after = retry_after
        self.persist = persist
