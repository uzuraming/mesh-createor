class DomainError(Exception):
    """利用者に見せてよい理由つきの失敗。"""


class ValidationError(DomainError):
    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))


class NotFound(DomainError):
    pass


class Forbidden(DomainError):
    pass


class LimitReached(DomainError):
    pass
