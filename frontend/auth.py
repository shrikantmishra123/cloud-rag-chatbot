import time


def active_id_token(user, now=None):
    if not user.get("is_logged_in", False):
        return None
    expiration = user.get("exp")
    if not isinstance(expiration, (int, float)) or expiration <= (time.time() if now is None else now):
        return None
    return user.tokens.get("id") or None