import logging
import traceback

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.paginator import InvalidPage
from django.db import DatabaseError, IntegrityError, InterfaceError, OperationalError
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler
from rest_framework_simplejwt.exceptions import TokenError

from base.utils import CustomException

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    """Every exception raised anywhere in a view — DRF's own, Django's, or
    ours — comes out the same {"status": {code, message}, "data"} shape as a
    successful response. Without this, only the success path used that
    envelope; a ValidationError or a plain 404 fell through to DRF's default
    {"detail": "..."} shape instead, which is the real bug behind
    "the format isn't used properly" — every response class needs to agree
    on one shape, not just the happy path.
    """
    exception_handler(exc, context)  # let DRF log/process normally first

    logger.exception(
        {
            "ref": "Exception caught in custom_exception_handler",
            "exception": str(exc),
            "traceback": traceback.format_exc(),
        }
    )

    code = status.HTTP_500_INTERNAL_SERVER_ERROR
    message = "Internal server error."
    detail = None

    for model in apps.get_models():
        if isinstance(exc, model.DoesNotExist):
            code = status.HTTP_404_NOT_FOUND
            message = f"No matching {model.__name__} was found."

    if isinstance(exc, KeyError):
        missing_field = str(exc).strip("'\"")
        code = status.HTTP_400_BAD_REQUEST
        message = f"The field '{missing_field}' is required."

    if isinstance(exc, (ValidationError, serializers.ValidationError)):
        code = status.HTTP_400_BAD_REQUEST
        message = "Please correct the errors below."
        detail = (
            exc.detail if isinstance(exc, serializers.ValidationError) else exc.messages
        )

    if isinstance(exc, (AuthenticationFailed, NotAuthenticated, TokenError)):
        code = status.HTTP_401_UNAUTHORIZED
        message = str(exc) or "Authentication failed."

    if isinstance(exc, PermissionDenied):
        code = status.HTTP_403_FORBIDDEN
        message = str(exc) or "You do not have permission to perform this action."

    if isinstance(exc, (Http404, NotFound)):
        code = status.HTTP_404_NOT_FOUND
        message = (
            str(exc.detail)
            if isinstance(exc, NotFound) and exc.detail
            else str(exc) or "The requested resource was not found."
        )

    if isinstance(exc, MethodNotAllowed):
        code = status.HTTP_405_METHOD_NOT_ALLOWED
        message = str(exc)

    if isinstance(exc, UnsupportedMediaType):
        code = status.HTTP_400_BAD_REQUEST
        message = str(exc)

    if isinstance(exc, ParseError):
        code = status.HTTP_400_BAD_REQUEST
        message = str(exc)

    if isinstance(exc, Throttled):
        code = status.HTTP_429_TOO_MANY_REQUESTS
        message = "Too many requests — please try again later."

    if isinstance(exc, InvalidPage):
        code = status.HTTP_400_BAD_REQUEST
        message = "Invalid page."

    if isinstance(exc, IntegrityError):
        code = status.HTTP_400_BAD_REQUEST
        message = "This action conflicts with existing data (a uniqueness or reference constraint was violated)."

    if isinstance(exc, (OperationalError, InterfaceError)):
        # Transient DB connection issue — 503 so a client can tell this apart
        # from a real bug and retry, rather than an undifferentiated 500.
        code = status.HTTP_503_SERVICE_UNAVAILABLE
        message = "Temporary database connection error — please try again."

    if isinstance(exc, ValueError):
        code = status.HTTP_400_BAD_REQUEST
        message = str(exc)

    if isinstance(exc, CustomException):
        code = exc.status_code
        message = str(exc)
        detail = exc.detail

    result = {"status": {"code": code, "message": message}, "data": detail}
    return Response(result, status=code)
