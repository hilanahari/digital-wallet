from pwdlib import PasswordHash

ph = PasswordHash.recommended()


def hash_password(password):
    return ph.hash(password)


def verify_password(password, password_hash):
    return ph.verify(password, password_hash)
