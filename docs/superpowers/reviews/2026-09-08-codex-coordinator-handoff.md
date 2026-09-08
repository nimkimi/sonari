# Native Codex coordinator handoff

Implementation branch: `build/codex-coordinator`, based on `7a51699`.
Initial green checkpoints: `135dc33` (historical insertion), `63242f7` (coordinator).
The final follow-up commit contains this report. No packaging, installer, doctor,
hook manifest, narrator internals, live auth/config or installation was changed.

## Exported seam

`SpeechDaemon.codex` owns one lazy `CodexCoordinator` worker. Constructor performs
no file IO and starts no thread. `submit_hook(envelope, timeout_s=2.0)` waits outside
the host lock. Normal success returns `{"ok": true}`; invalid/degraded/timed-out
normal work returns `{"ok": false}`. Permission failure returns `{"decision": null}`.
Successful permission registration returns the exact internal
`{__await_decision__: true, session: internal_key, pending: captured_object}`
sentinel. Guarded socket dispatch alone calls `_await_permission_decision`.

Envelope:

```
{
  type: "codex_hook",
  event: "SessionStart" | "UserPromptSubmit" | "Stop" | "Interrupt" |
         "PreToolUse" | "PostToolUse" | "PermissionRequest" | "SessionEnd",
  payload: <native hook JSON, including session_id and applicable turn_id>,
  attachment: {
    transcript_path: <exact absolute path>,
    size: <capture-time st_size>, device: <st_dev>, inode: <st_ino>,
    codex_home: <effective absolute auth root>,
    term_program: <optional string>, tty: <optional string>,
    iterm_session_id: <optional string>
  }
}
```

No outer `session` or `agent` is accepted. SessionEnd may lack capture stat only
for an already validated attachment: departure must still work when its file has
disappeared. Other missing stat is explicit capture degradation/native fallback.

Capability PING returns `{ok:true, capabilities:{session_source:1,
codex_transcript:1}}`; plain PING remains `{ok:true}`. STATUS adds
`codex:{degraded:bool, attached:int, active:int}`. Initial capture failure can be
degraded with zero attachments; an idle empty daemon is not degraded. Reader
activity never substitutes for terminal liveness.

`source_context(internal_session)` returns frozen
`SourceContext(native_session_id, model, codex_home, transcript_path)`, including
inactive restored attachments. Caller holds the host lock while capturing it.
It neither reads files nor clears quarantine. `snapshot()` follows the same lock
contract. Restored attachment candidates are validated before any host adoption.

## Behavior and evidence

Exact opened regular-file headers match the native UUID; reads and mapper staging
are outside the host lock. Metadata bootstrap uses a capped suffix ending at the
hook's captured size, never historical-message replay. Complete-line cursors,
mapper state, bindings and bounded per-session history publish together. Existing
heard-entry identities survive staging. Speech failures cannot undo an accepted
capture; parse failure cannot advance its cursor. File events bypass activity and
source-normalization dispatch.

Per-session hook order survives continuation batching; other sessions and hotkeys
remain serviceable. One worker, a 64-job waiting queue, 64 KiB read cycles, 128
records per cycle, 1 MiB record cap, and 4 MiB total partial-buffer cap bound work.
Idle polling does not dirty persistence. Oversized/malformed lines diagnose gaps
and skip only at a known newline. Pending-buffer exhaustion degrades without
acknowledging the incomplete text.

Permission cancellation remains bounded even while a deliberately stalled
announcement holds the host lock. Exact pending-object assignment and sentinel
publication serialize together. Interrupt, superseding turn, SessionEnd and
shutdown release requests without approval. Stop/file pairs and duplicate Submit
share mapper/applied-turn facts. Questions retain exact call ownership. Native
plans/questions use the shared decision announce seam, including terminal-only
advisory framing and contextual picker availability.

`interrupt_audio` is an explicit policy seam (`True` stops arrived same-session
speech; `False` preserves it). Both paths preserve history and foreign-session
speech. Constructor default remains `None`, meaning the owner policy has not
been selected; no config default or installation choice was introduced here.
Packaging must supply the separately approved policy before shipping.

Observed truncation degrades capture while preserving terminal/history. Verified
inode replacement reattaches at the new hook boundary. Same-inode truncation and
regrowth beyond the cursor between observations is indistinguishable from normal
append with size/device/inode evidence. The owner explicitly accepted this limit;
older hook watermarks must never be treated as proof of truncation.

Focused final verification: **342 passed in 1.57 seconds**, covering the 30 real
coordinator-worker cases, 7 real-file reader cases, mapper/Claude hooks and existing
history, persistence, dispatch, decision, expiry, answerability and announce owners.
All tests used disposable child HOME and inert backends, with bytecode disabled
and checkout caches cleared before/after. HOME residue was empty before cleanup.
`git diff --check` passed. Parent owns final full suite, base-red, mutation,
independent review, native binary integration and packaging/installation gates.
