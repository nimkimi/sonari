from __future__ import annotations

from sonari.daemon.host import SpeechDaemon
from sonari.daemon.bootstrap import main, ensure_running
from sonari.daemon.registry import assert_complete
from sonari.protocol import MsgType, all_msg_types

# Every registry-dispatched MsgType must have a registered handler — a dropped
# @handler becomes an import-time error, not a silent runtime no-op.
# UNROUTED: types the completeness check must NOT demand a handler for.
# CODEX_HOOK has no registry handler at all: the socket path
# (host._handle_message_guarded) hands it straight to the Codex coordinator,
# which validates and schedules it off the registry. Pinned by
# tests/test_daemon_registry.py::test_unrouted_exemption_is_exactly_codex_hook
# and ::test_codex_hook_has_no_registry_handler_even_after_a_daemon_is_built.
UNROUTED = frozenset({MsgType.CODEX_HOOK})
ROUTED_TYPES = all_msg_types() - UNROUTED
assert_complete(sorted(ROUTED_TYPES))

__all__ = ["SpeechDaemon", "main", "ensure_running"]
