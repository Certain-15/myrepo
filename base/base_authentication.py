from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

from base.strings import AUTHENTICATION_FAILED


class JWTCustomAuthentication(JWTAuthentication):
    """Validates the JWT itself, then also checks it exists in the DB-backed
    Token table so logout can revoke a token immediately instead of waiting
    for it to expire.

    Raises InvalidToken (an AuthenticationFailed subclass DRF knows how to
    turn into a clean 401) rather than a bare TokenError, which DRF's
    exception handler doesn't recognize and would otherwise surface as an
    unhandled 500.
    """

    def get_validated_token(self, raw_token):
        from user.models import Token

        validated_token = super().get_validated_token(raw_token)
        if not Token.objects.filter(token=raw_token.decode("utf-8")).exists():
            raise InvalidToken(AUTHENTICATION_FAILED)
        return validated_token
