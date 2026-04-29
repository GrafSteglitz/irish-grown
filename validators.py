import re
from werkzeug.security import check_password_hash


def validate_password(password: str):
    complexity_pattern = r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*])[A-Za-z\d!@#$%^&*]{8,30}$"
    blacklist = [
        "12345", "54321", "123456", "abcdef", "qwerty", "password",
        "admin", "welcome", "p@ssword", "letmein"
    ]
    if not re.match(complexity_pattern, password):
        errors = []
        if len(password) < 8:               errors.append("Minimum 8 characters")
        if len(password) > 30:              errors.append("Maximum 30 characters")
        if not re.search(r"[A-Z]", password): errors.append("Uppercase letter")
        if not re.search(r"[a-z]", password): errors.append("Lowercase letter")
        if not re.search(r"\d",    password): errors.append("Digit")
        if not re.search(r"[!@#$%^&*]", password): errors.append("Special character")
        return False, f"Complexity failed: {', '.join(errors)}"
    pw_lower = password.lower()
    for forbidden in blacklist:
        if forbidden in pw_lower:
            return False, f"Security risk: Contains forbidden sequence '{forbidden}'"
    return True, "Password is valid and secure."


def validate_username(username: str):
    if len(username) < 3:
        return False, "Username must be at least 3 characters"
    if len(username) > 50:
        return False, "Username too long (max 50 characters)"
    if not re.match(r'^[a-zA-Z0-9_]+$', username):
        return False, "Username may only contain letters, digits, and underscores"
    return True, "Username ok"


def check_password(username: str, plain_password: str) -> bool:
    """Verify a producer login attempt against the database."""
    from db import db_fetchone
    row = db_fetchone(
        "SELECT password_hash FROM producers WHERE username = %s",
        (username,)
    )
    if not row or not row.get("password_hash"):
        return False
    stored = row["password_hash"]
    if stored.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored, plain_password)
    # Legacy plaintext (should not exist after migration)
    return stored == plain_password
