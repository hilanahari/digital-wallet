class WalletError(Exception):
    pass


class AccountNotFoundError(WalletError):
    pass


class SameAccountError(WalletError):
    pass


class InsufficientFundsError(WalletError):
    pass


class UsernameTakenError(WalletError):
    pass


class InvalidCredentialsError(WalletError):
    pass


class NotAuthenticatedError(WalletError):
    pass


class IdempotencyKeyMismatchError(WalletError):
    pass
