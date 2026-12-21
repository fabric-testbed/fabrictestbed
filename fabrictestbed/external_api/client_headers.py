#!/usr/bin/env python3
# MIT License
#
# Author: Komal Thareja (kthare10@renci.org)
"""
Headers that identify the client on every request to the Orchestrator and the Credential Manager.

Every request carries ``User-Agent: fabrictestbed/<version>``. An application built on this library
(LoomAI, for example) can add its own headers in two ways:

- :func:`set_client_headers` for headers that hold for the whole process, such as the application
  name and version.
- :func:`client_headers` for headers that hold for one unit of work, such as who asked for it (a
  user or an agent). It sets a context variable, so concurrent requests in threads or asyncio tasks
  each keep their own value.

Context headers override process headers, which override the defaults. The services use these
headers for metrics only; they are declared by the client and are not checked, so they must not be
used for access decisions.

:func:`orchestrator_token` is the one setting here that the services do check: inside its block,
Orchestrator requests carry the given token (an agent token, for example) instead of the caller's.
"""
from __future__ import annotations

import contextlib
import threading
from contextvars import ContextVar
from typing import Callable, Dict, Iterator, Mapping, Optional, Union

USER_AGENT_HEADER = "User-Agent"

_lock = threading.Lock()
_process_headers: Dict[str, str] = {}
_context_headers: ContextVar[Optional[Dict[str, str]]] = ContextVar("fabrictestbed_client_headers", default=None)


def _user_agent() -> str:
    from fabrictestbed import __version__
    return f"fabrictestbed/{__version__}"


def _clean(headers: Optional[Mapping[str, str]]) -> Dict[str, str]:
    result = {}
    for name, value in (headers or {}).items():
        if value is None:
            continue
        value = str(value)
        if "\r" in value or "\n" in value:
            raise ValueError(f"Header {name} contains a line break")
        result[str(name)] = value
    return result


def set_client_headers(headers: Optional[Mapping[str, str]]) -> None:
    """
    Set the headers sent with every request from this process, replacing any set before.
    Pass None or an empty mapping to clear them.
    """
    cleaned = _clean(headers)
    global _process_headers
    with _lock:
        _process_headers = cleaned


@contextlib.contextmanager
def client_headers(headers: Optional[Mapping[str, str]]) -> Iterator[None]:
    """
    Add headers to the requests made inside this block, in this thread or task only.
    Nested blocks add to the headers of the enclosing block.
    """
    merged = dict(_context_headers.get() or {})
    merged.update(_clean(headers))
    token = _context_headers.set(merged)
    try:
        yield
    finally:
        _context_headers.reset(token)


def get_client_headers() -> Dict[str, str]:
    """Headers to send with a request: the defaults, then process headers, then context headers."""
    result = {USER_AGENT_HEADER: _user_agent()}
    with _lock:
        result.update(_process_headers)
    result.update(_context_headers.get() or {})
    return result


# ---- Orchestrator token for one block of work

TokenSource = Union[str, Callable[[], str]]

_orchestrator_token: ContextVar[Optional[TokenSource]] = ContextVar("fabrictestbed_orchestrator_token",
                                                                     default=None)


def _check_token(token) -> str:
    token = str(token).strip() if token is not None else ""
    if not token or any(c in token for c in "\r\n "):
        raise ValueError("Orchestrator token must be a non-empty token without whitespace")
    return token


@contextlib.contextmanager
def orchestrator_token(token: Optional[TokenSource]) -> Iterator[None]:
    """
    Send another token instead of the caller's on Orchestrator requests made inside this block, in
    this thread or task only. An application uses it to act under a narrower token, such as an agent
    token from the Credential Manager (``POST /credmgr/tokens/create_agent``), which the Orchestrator
    limits to the slices in its scope.

    ``token`` is the token, or a callable returning it. A callable is called on each Orchestrator
    request that sends a token, so the token is obtained only when one is needed and can be renewed
    in between; if it raises, that request fails with its exception and is not sent with the
    caller's token instead.

    Only Orchestrator requests are affected: the Credential Manager and other services keep the
    caller's token, so token refresh is unchanged. Requests that send no token stay unauthenticated.
    ``None`` leaves the enclosing block's token, if any, in force.
    """
    if token is not None and not callable(token):
        token = _check_token(token)
    current = _orchestrator_token.get()
    handle = _orchestrator_token.set(token if token is not None else current)
    try:
        yield
    finally:
        _orchestrator_token.reset(handle)


def get_orchestrator_token() -> Optional[str]:
    """
    The token set by the innermost :func:`orchestrator_token` block, or None. A callable is called
    here; its exceptions propagate.
    """
    source = _orchestrator_token.get()
    if source is None:
        return None
    return _check_token(source() if callable(source) else source)
