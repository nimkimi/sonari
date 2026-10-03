from __future__ import annotations

import ast
import os

import pytest


def test_handlers_is_dict_and_starts_empty():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        assert isinstance(reg.HANDLERS, dict)
        assert reg.HANDLERS == {}
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


def test_handler_decorator_registers_and_returns_fn():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        def my_fn(ctx, msg):
            return "ok"

        result = reg.handler("ping")(my_fn)
        assert result is my_fn          # decorator returns fn (stackable)
        assert reg.HANDLERS["ping"] is my_fn
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


def test_dispatch_unknown_type_returns_none_no_raise():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        result = reg.dispatch(object(), {"type": "no_such_type"})
        assert result is None
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


def test_dispatch_missing_type_key_returns_none():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        result = reg.dispatch(object(), {})
        assert result is None
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


def test_dispatch_calls_registered_handler():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        calls = []

        @reg.handler("foo")
        def _h(ctx, msg):
            calls.append((ctx, msg))
            return "result"

        ctx = object()
        msg = {"type": "foo"}
        result = reg.dispatch(ctx, msg)
        assert result == "result"
        assert calls == [(ctx, msg)]
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


def test_assert_complete_raises_on_missing_type():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        @reg.handler("type_a")
        def _ha(ctx, msg):
            return None

        # type_b is NOT registered; assert_complete should raise naming it
        with pytest.raises((AssertionError, Exception)) as exc_info:
            reg.assert_complete(["type_a", "type_b"])
        assert "type_b" in str(exc_info.value)
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)


# ------------------------------------------------------------------ #
# Task 3.5 pins — every MsgType key has a handler + negative guard    #
# ------------------------------------------------------------------ #
# NOTE: "pins" here = test fixtures pinned to the protocol, unrelated to the
# (now-removed) pin_toggle feature.

from sonari.protocol import MsgType as _MsgType

_DAEMON_INIT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "src", "sonari", "daemon", "__init__.py")


def _routed_types():
    """The derived completeness set, sorted. Imported inside the call so the
    package (and its import-time assert) loads in the test, not at collection."""
    from sonari.daemon import ROUTED_TYPES
    return sorted(ROUTED_TYPES)


def test_completeness_is_derived_not_hand_listed():
    """daemon/__init__.py checks completeness exactly once, and never over a
    hand-written list: the set derives from protocol.all_msg_types(), so a hand
    list (which went stale in three directions before trim wave 1) cannot regrow."""
    with open(_DAEMON_INIT, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and (
            (isinstance(n.func, ast.Name) and n.func.id == "assert_complete")
            or (isinstance(n.func, ast.Attribute) and n.func.attr == "assert_complete"))
    ]
    assert len(calls) == 1, "expected exactly one assert_complete(...) call"
    literals = [a for a in calls[0].args if isinstance(a, (ast.List, ast.Tuple, ast.Set))]
    assert literals == [], "assert_complete must take the derived set, not a literal"


def test_unrouted_exemption_is_exactly_codex_hook():
    """The ONLY type the completeness check may skip is CODEX_HOOK (see the
    comment above UNROUTED in daemon/__init__.py). Widening it is a decision."""
    from sonari.daemon import UNROUTED
    assert UNROUTED == frozenset({_MsgType.CODEX_HOOK})


def test_codex_hook_has_no_registry_handler_even_after_a_daemon_is_built():
    """Building a daemon imports daemon/codex.py; no CODEX_HOOK handler may exist
    afterwards (the socket path hands it straight to the coordinator)."""
    from tests.daemon_helpers import make_daemon
    make_daemon(foreground=None)
    import sonari.daemon.registry as reg
    assert _MsgType.CODEX_HOOK not in reg.HANDLERS


def test_every_routed_type_has_a_handler():
    """Every registry-dispatched MsgType must have a handler after the package
    is imported. (CODEX_HOOK is exempt: it has no registry handler; see the
    absence pin above.)"""
    import sonari.daemon  # noqa: F401 — side-effect: registers all @handler thunks
    import sonari.daemon.registry as reg
    missing = [t for t in _routed_types() if t not in reg.HANDLERS]
    assert missing == [], "Missing handlers: {0}".format(missing)


def test_every_registered_handler_is_a_msgtype():
    """No orphan @handler for a retired wire type (e.g. a leftover
    on_set_minqueue after trim wave 1 retired SET_MINQUEUE)."""
    import sonari.daemon  # noqa: F401
    import sonari.daemon.registry as reg
    from sonari import protocol
    orphans = sorted(set(reg.HANDLERS) - protocol.all_msg_types())
    assert orphans == [], "Handlers for no MsgType: {0}".format(orphans)


def test_permission_request_handler_fn_name():
    import sonari.daemon  # noqa: F401
    import sonari.daemon.registry as reg
    fn = reg.HANDLERS.get(_MsgType.PERMISSION_REQUEST)
    assert fn is not None
    assert fn.__name__ == "on_permission_request"


def test_answer_permission_handler_fn_name():
    import sonari.daemon  # noqa: F401
    import sonari.daemon.registry as reg
    fn = reg.HANDLERS.get(_MsgType.ANSWER_PERMISSION)
    assert fn is not None
    assert fn.__name__ == "on_answer_permission"


def test_negative_assert_complete_names_missing_type():
    """Pop one registered type, assert_complete must raise naming it, restore."""
    import sonari.daemon  # noqa: F401 — ensure handlers are populated
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    popped = reg.HANDLERS.pop("ping")
    try:
        with pytest.raises(AssertionError) as exc_info:
            reg.assert_complete(_routed_types())
        assert "ping" in str(exc_info.value)
    finally:
        reg.HANDLERS["ping"] = popped


def test_assert_complete_noop_when_all_present():
    import sonari.daemon.registry as reg
    saved = dict(reg.HANDLERS)
    reg.HANDLERS.clear()
    try:
        @reg.handler("type_x")
        def _hx(ctx, msg):
            return None

        @reg.handler("type_y")
        def _hy(ctx, msg):
            return None

        # Should not raise
        reg.assert_complete(["type_x", "type_y"])
    finally:
        reg.HANDLERS.clear()
        reg.HANDLERS.update(saved)
