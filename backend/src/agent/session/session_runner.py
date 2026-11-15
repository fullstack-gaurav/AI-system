from uuid import uuid4


def session_creation() -> str:
    return str(uuid4())[:6]




