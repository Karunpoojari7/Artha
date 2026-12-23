"""Standardized ARTHA API error envelope and exception handlers."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import correlation_id_ctx, generate_correlation_id

logger = logging.getLogger("artha.errors")


class ArthaError(Exception):
    """Base application error returning stable error codes without internal leaks."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _error_payload(code: str, message: str) -> dict[str, dict[str, str]]:
    corr_id = correlation_id_ctx.get() or generate_correlation_id()
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": corr_id,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers to FastAPI app."""

    @app.exception_handler(ArthaError)
    async def artha_error_handler(_: Request, exc: ArthaError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning("Request validation failed: %s", exc.errors())
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                "VALIDATION_ERROR",
                "The request payload or parameters failed validation.",
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "INTERNAL_ERROR",
                "An unexpected internal error occurred.",
            ),
        )
