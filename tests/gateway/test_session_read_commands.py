"""Read/report slash commands run their real gateway handler for a LOCAL session (and only reads)."""
import asyncio
import json
import os
from http.server import ThreadingHTTPServer
from pathlib import Path
import signal
import subprocess
import threading
import time

import pytest

from tests.gateway.fixtures.local_recovery_probe import Model, child_env, daemon, rpc, websocket


def test_memory_review_verbs_are_local_session_controls():
    from gateway.session_commands import command_verdict

    assert command_verdict('memory', '') == 'read'
    assert command_verdict('memory', 'pending') == 'read'
    for args in ('approve entry-1', 'apply entry-1', 'reject all', 'deny entry-1', 'drop entry-1',
                 'approval on', 'mode off'):
        assert command_verdict('memory', args) == 'control'
    assert command_verdict('memory', 'search user') == 'refused'
