"""Regression for #115702: a paid Nous model behind an empty credit balance answers HTTP 404
``insufficient_credits_for_paid_model``. The code must classify as billing (fallback chain armed,
no retry burn) and the resulting switch must be a WARNING naming the failing profile and remedy.
"""

import logging

from agent.chat_completion_helpers import _log_fallback_activated
from agent.error_classifier import FailoverReason, classify_api_error
from snxx_constants import reset_snxx_home_override, set_snxx_home_override


class _StatusError(Exception):
    def __init__(self, message, status_code, body):
        super().__init__(message)
        self.status_code = status_code
        self.body = body




