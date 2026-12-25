"""Errors a shopper can put right, in words the website can show."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ShopperError(Exception):
    """Say what is wrong, and with which field of the form."""

    def __init__(self, field: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.field = field
        self.message = message
        self.status = status


def answer_problem(request: Request, problem: ShopperError) -> JSONResponse:
    return JSONResponse(
        {"problems": {problem.field: problem.message}}, problem.status
    )


def answer_bad_input(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    """List what is wrong without repeating what was typed.

    The usual answer repeats the input, which could be a password.
    """
    problems = {}
    for item in error.errors():
        field = str(item["loc"][-1]) if item["loc"] else "form"
        reason = item.get("ctx", {}).get("error")
        text = str(reason) if reason else item["msg"]
        problems.setdefault(field, text)
    return JSONResponse({"problems": problems}, 422)
