from frontend.auth import active_id_token


class User(dict):
    def __init__(self, claims, token):
        super().__init__(claims)
        self.tokens = {"id": token}


def test_active_token_requires_login_expiry_and_token():
    assert active_id_token(User({"is_logged_in": True, "exp": 101}, "jwt"), now=100) == "jwt"
    assert active_id_token(User({"is_logged_in": True, "exp": 100}, "jwt"), now=100) is None
    assert active_id_token(User({"is_logged_in": False, "exp": 101}, "jwt"), now=100) is None
    assert active_id_token(User({"is_logged_in": True}, "jwt"), now=100) is None
    assert active_id_token(User({"is_logged_in": True, "exp": 101}, None), now=100) is None


def test_frontend_shows_sign_in_without_credentials():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "frontend" / "app.py").run()
    assert not app.exception
    assert any(button.label == "Sign in with Google" for button in app.button)