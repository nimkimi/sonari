from __future__ import annotations

from sonari.daemon.host import SpeechDaemon
from sonari.daemon.bootstrap import main, ensure_running
from sonari.daemon.registry import assert_complete
from sonari.protocol import MsgType, all_msg_types

# Every registry-dispatched MsgType must have a registered handler — a dropped
# @handler becomes an import-time error, not a silent runtime no-op.
# UNROUTED: types the completeness check must NOT demand a handler for.
# CODEX_HOOK: the socket path (host._handle_message_guarded) hands it straight
# to the Codex coordinator, and daemon/codex.py — which holds its @handler —
# is imported lazily when SpeechDaemon builds that coordinator, so at package
# import it has no handler and demanding one would stop the daemon starting.
# Pinned by
# tests/test_daemon_registry.py::test_unrouted_exemption_is_exactly_codex_hook.
UNROUTED = frozenset({MsgType.CODEX_HOOK})
ROUTED_TYPES = all_msg_types() - UNROUTED
assert_complete(sorted(ROUTED_TYPES))

__all__ = ["SpeechDaemon", "main", "ensure_running"]
