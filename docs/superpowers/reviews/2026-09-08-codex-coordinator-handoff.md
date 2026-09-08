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

## Independent review corrections

All four independently reported failures reproduced against `4467991` and now
have permanent regression coverage in their owning clusters:

- `57cd213`: guarded native dispatch schedules directly before acquiring the host
  transaction. The registration deadline starts at `submit_hook` entry; invalid
  capture-stat degradation runs on the worker. Both valid and invalid permission
  requests return fallback within a 50 ms budget while the host lock remains held
  for the test’s 200 ms observation, with no pending ask appearing after release.
- `6f2f5b4`: the actively completing SessionEnd job is excluded from its own lifecycle
  cancellation. Its ACK publishes after lifecycle returns; queued/in-flight other
  work still invalidates normally. A deterministic pause after removal proves no
  premature fallback completion.
- `ea7bd58`: current file size must cover a future capture watermark before and after
  the bounded read. A shrink above the committed cursor can no longer masquerade
  as a completed barrier. An older hook watermark remains a no-op without rewind.
- `cf3b886`: native Submit and existing FLUSH share `finish_prompt_reset` for deferred
  resume and restore cues. Native state publication still assigns the history turn
  once; duplicate Submit preserves arrived speech and does not repeat these cues.

Final review-delta verification: **197 passed in 6.96 seconds**, including the
four unchanged external reviewer probes and the affected deadline, reader,
permission, persistence, voice-state and control-cue owners. Probe contents were
copied temporarily under the suite’s `tests/` isolation scope and removed afterward.
Disposable HOME residue was empty; bytecode was disabled/cleared; diff check clean.
An earlier run using the probe’s external path passed too but generated a
keepalive WAV in its disposable HOME because that path bypassed suite-scoped
isolation. That residue was inspected before cleanup; no live HOME was touched.
Independent delta review and final integration gates remain with the parent.


## Native model integration correction

The real packaged-hook probe found that native hook model metadata never reached
SessionSource, while SourceContext only consulted the mapper's current turn.
SessionStart without a turn therefore could not supply a model, and even captured
turn_context models left narrator routing without matching source metadata.

The coordinator now stages an immutable SessionSource replacement before publishing
history/cursor state. SourceContext reads that same durable value, including after
inactive restore. A valid nonempty current-turn hook model is observed after its
file barrier and also seeds the current mapper turn; later current turn_context
records may replace it. Unsupported nonempty names replace older names so routing
can reject them honestly. Empty, malformed UTF-8, and late old-turn metadata do not
replace the current model. SessionStart may supply session metadata without opening
a history turn. Bootstrap metadata is seeded once and cannot undo a newer hook
observation; duplicate Submit does not replay it. Never-observed models remain None.

No envelope, persistence schema, mapper, packaging or narrator interface changed.
Seven new functions/eight cases extend existing owners without modifying old tests.
Base `139c98f`: seven failures and one marked characterization pass. Final focused
cluster: 291 passing; all disposable HOME residues empty and bytecode disabled and
cleared. Exact red evidence: `/private/tmp/sonari-model-red-bl62axda/base-red.log`.
Parent retains independent review, mutation gates and packaged integration replay.
