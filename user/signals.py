import logging

from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

logger = logging.getLogger(__name__)


@receiver(user_logged_in)
def log_session_login(sender, request, user, **kwargs):
    # Covers Django admin and any other session-based login — the DRF
    # API login (user.views.LoginView) authenticates directly without
    # calling django.contrib.auth.login(), so it never reaches here and
    # is logged separately, at the point that actually handles it.
    logger.info(
        "Session login succeeded",
        extra={"user_id": str(user.id), "role": getattr(user, "role", None)},
    )


@receiver(user_login_failed)
def log_session_login_failure(sender, credentials, request=None, **kwargs):
    # Django already redacts the password in `credentials` before this
    # signal fires — safe to log as-is.
    logger.warning("Session login failed", extra={"credentials": credentials})


@receiver(user_logged_out)
def log_session_logout(sender, request, user, **kwargs):
    if user is not None:
        logger.info("Session logout", extra={"user_id": str(user.id)})
