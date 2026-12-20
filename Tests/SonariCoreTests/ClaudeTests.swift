import Foundation
import Testing
@testable import SonariCore

func fixture(_ name: String) -> [UInt8] {
    Array(FileManager.default.contents(atPath: "Tests/Fixtures/claude/\(name).json")!)
}


@Suite struct AdapterTests {
    let id = "7f3c9a2e-1b4d-4e8f-9a6c-2d5e8f1b3c7a"

    @Test func messageDisplay() {
        let (name, events) = ClaudeAdapter.events(fixture("message-display"))
        #expect(name == "MessageDisplay")
        #expect(events == [Event(session: id, label: "web", kind: .prose(
            text: "Here is the plan.\nFirst we read the config", turn: "turn_01", message: "msg_01",
            index: 0, final: false))])
    }

    @Test func subagentBatchIsMarked() {
        #expect(ClaudeAdapter.events(fixture("subagent-display")).events.first?.subagent == true)
    }

    @Test func stopGivesFinalTextThenTurnDone() {
        #expect(ClaudeAdapter.events(fixture("stop")).events.map(\.kind) == [
            .final("Done. The login works again."),
            .status(.turnDone(background: true)),
        ])
        let quiet = Hook.event("Stop", "s", ["background_tasks": [Any](), "session_crons": [String: Any]()])
        #expect(ClaudeAdapter.events(quiet).events.last?.kind == .status(.turnDone(background: false)))
        let cron = Hook.event("Stop", "s", ["session_crons": [["id": "c"]]])
        #expect(ClaudeAdapter.events(cron).events.last?.kind == .status(.turnDone(background: true)))
    }

    @Test func statusEvents() {
        #expect(ClaudeAdapter.events(fixture("user-prompt-submit")).events.map(\.kind) == [.status(.turnStart)])
        #expect(ClaudeAdapter.events(fixture("stop-failure")).events.map(\.kind) == [.status(.error("rate_limit"))])
        #expect(ClaudeAdapter.events(fixture("interrupt")).events.map(\.kind) == [.status(.interrupted(byUser: true))])
        #expect(ClaudeAdapter.events(Hook.event("Interrupt", "s", ["source": "system"])).events.map(\.kind)
            == [.status(.interrupted(byUser: false))])
        #expect(ClaudeAdapter.events(fixture("session-end")).events.map(\.kind) == [.status(.ended)])
    }

    @Test func unknownOrInvalidMapsToNothing() {
        #expect(ClaudeAdapter.events(Hook.event("PostToolUse", "s")).events.isEmpty)
        #expect(ClaudeAdapter.events(Hook.body(["hook_event_name": "Stop"])).events.isEmpty)
        #expect(ClaudeAdapter.events(Hook.body(["hook_event_name": "Stop", "session_id": ""])).events.isEmpty)
        #expect(ClaudeAdapter.events(Array("not json".utf8)).name == "invalid")
    }

    @Test func labelIsTheFolder() {
        #expect(ClaudeAdapter.events(Hook.event("SessionEnd", "s", cwd: "/a/b/")).events.first?.label == "b")
        #expect(ClaudeAdapter.events(Hook.body(["hook_event_name": "SessionEnd", "session_id": "s"])).events.first?.label == "session")
    }
}

@Suite struct ClaudeScenarioTests {
    /// The M2 done criterion: two interleaved sessions, tool events between
    /// batches, read complete and in order.
    @Test func twoInterleavedSessionsReadCompleteAndInOrder() {
        var h = Harness()
        h.boot()
        let web = { (b: String, i: Int, f: Bool) in Hook.display("A", b, index: i, final: f, cwd: "/p/web") }
        let api = { (b: String, i: Int, f: Bool) in Hook.display("B", b, index: i, final: f, cwd: "/p/api") }
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        h.claude(Hook.event("UserPromptSubmit", "B", cwd: "/p/api"))
        h.claude(web("Reading the code.\nThe bug is in\n", 0, false))
        h.claude(Hook.event("PostToolUse", "A", cwd: "/p/web", ["tool_name": "Read"]))
        h.claude(api("Tests pass.\n", 0, false))
        h.claude(Hook.event("PreToolUse", "B", cwd: "/p/api", ["tool_name": "Bash"]))
        h.claude(web("the token check.\n", 1, false))
        h.claude(api("All green.\n", 1, true))
        h.claude(Hook.event("PostToolUse", "A", cwd: "/p/web", ["tool_name": "Edit"]))
        h.claude(web("Fixed it", 2, true))
        h.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "Fixed it"]))
        h.claude(Hook.event("Stop", "B", cwd: "/p/api", ["last_assistant_message": "All green."]))
        h.drain()
        // A's submit holds the voice through B's submit (during A's grace).
        #expect(h.heard == ["Reading the code.", "The bug is in the token check.", "Fixed it",
                            "Session 2, api.", "Tests pass.", "All green."])
        #expect(h.effects.filter { $0 == .earcon(.done) }.count == 2)
        // The log carries event kinds and counts, never spoken text.
        for case let .log(line) in h.effects { #expect(!line.contains("bug") && !line.contains("green")) }
    }

    /// `claude -p`: one call per message, index 0, final, the full text.
    @Test func printModeMessageIsReadOnceNotTwice() {
        var h = Harness()
        h.boot()
        h.claude(Hook.display("P", "Line one.\nLine two.\n\n- a point\n", final: true))
        h.claude(Hook.event("Stop", "P", ["last_assistant_message": "Line one.\nLine two."]))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "Line one.", "Line two.", "a point"])
    }

    @Test func childRequestsAreIgnored() {
        var h = Harness()
        h.boot()
        h.claude(Hook.display("C", "Nested.\n", final: true), child: true)
        #expect(h.reply.isEmpty)
        #expect(h.state.sessions.isEmpty && h.state.inFlight == nil)
    }
}

@Suite struct SessionRuleTests {
    func started() -> Harness { .booted() }

    /// The speaker keeps the voice for the grace; then the move is announced.
    @Test func speakerKeepsTheVoiceThroughTheGrace() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n", cwd: "/p/web"))
        h.finishCurrent()  // announcement
        h.finishCurrent()  // a1; A's queue is empty: the grace starts
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/api"))
        #expect(h.state.inFlight == nil && h.state.grace != nil)
        h.claude(Hook.display("A", "a2.\n", index: 1, cwd: "/p/web"))
        #expect(h.state.inFlight?.text == "a2.")
        h.drain()
        #expect(h.heard == ["Session 1, web.", "a1.", "a2.", "Session 2, api.", "b1."])
    }

    @Test func staleGraceTimerIsIgnored() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n"))
        h.finishCurrent()
        h.finishCurrent()
        let stale = h.state.grace!
        h.claude(Hook.display("A", "a2.\n", index: 1))
        h.finishCurrent()
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/b"))
        #expect(h.send(.timer(.grace(stale))).isEmpty)
        #expect(h.state.inFlight == nil)
    }

    /// An arrival into an idle fleet speaks at once.
    @Test func idleFleetSpeaksAtOnce() {
        var h = started()
        h.claude(Hook.display("A", "Hello.\n"))
        #expect(h.state.inFlight?.text == "Session 1, app.")
    }

    /// A boundary flushes the partial sentence first; so does idleness.
    @Test func boundaryAndIdlenessFlushThePartial() {
        var h = started()
        h.claude(Hook.display("A", "Waiting on\n"))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "Waiting on"]))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "Waiting on"])

        var g = started()
        g.claude(Hook.display("A", "Half a\n"))
        #expect(g.state.sessions["A"]!.pending.isEmpty)
        let fired = g.fire(\.isFlush)
        #expect(fired)
        #expect(g.state.inFlight?.text == "Session 1, app.")
        g.claude(Hook.display("A", "thought.\n", index: 1))
        g.drain()
        #expect(g.heard == ["Session 1, app.", "Half a", "thought."])
    }

    @Test func staleFlushTimerIsIgnored() {
        var h = started()
        h.claude(Hook.display("A", "One\n"))
        h.claude(Hook.display("A", "two\n", index: 1))
        h.fire(\.isFlush)  // the first, superseded by the second batch
        #expect(h.state.sessions["A"]!.pending.isEmpty && h.state.inFlight == nil)
    }

    /// A submit takes the voice when it is idle, and never cuts.
    @Test func submitTakesAnIdleVoiceOnly() {
        var h = started()
        h.claude(Hook.display("A", "a1.\na2.\n", cwd: "/p/web"))
        h.finishCurrent()  // announcement; a1 now plays
        h.claude(Hook.event("UserPromptSubmit", "B", cwd: "/p/api"))
        #expect(h.state.speaker == "A" && h.state.inFlight?.text == "a1.")

        var g = started()
        g.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        g.claude(Hook.display("B", "b1.\n", cwd: "/p/api"))
        #expect(g.state.inFlight == nil)  // A holds the voice for the grace
        g.claude(Hook.display("A", "Reply.\n", cwd: "/p/web"))
        g.drain()
        // The user typed in A: its reply needs no announcement.
        #expect(g.heard == ["Reply.", "Session 2, api.", "b1."])
    }

    /// The speaker's grace holds the voice: a submit elsewhere (maybe a
    /// background turn) does not take it between the speaker's sentences.
    @Test func submitDuringTheSpeakersGraceDoesNotTakeTheVoice() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n", cwd: "/p/web"))
        h.finishCurrent()
        h.finishCurrent()  // A's queue is dry: its grace runs
        h.claude(Hook.event("UserPromptSubmit", "B", cwd: "/p/api"))
        #expect(h.state.speaker == "A")
        h.claude(Hook.display("A", "a2.\n", index: 1, cwd: "/p/web"))
        #expect(h.state.inFlight?.text == "a2.")
    }

    @Test func finalsModeReadsOnlyStopText() {
        var h = Harness()
        h.state = State(mode: .finals)
        h.boot()
        h.claude(Hook.display("A", "Streamed.\n", final: true))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "The **answer**."]))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "The answer."])
    }

    @Test func alertsModeReadsNothingButSounds() {
        var h = Harness()
        h.state = State(mode: .alerts)
        h.boot()
        h.claude(Hook.display("A", "Streamed.\n", final: true))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "Answer."]))
        h.drain()
        #expect(h.heard.isEmpty && h.effects.contains(.earcon(.done)))
    }

    @Test func modeChangeAppliesFromTheNextTurn() {
        var h = started()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.state.mode = .alerts
        h.claude(Hook.display("A", "Still full.\n", final: true))
        h.claude(Hook.event("Stop", "A"))
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.display("A", "Now quiet.\n", final: true, turn: "t2"))
        h.drain()
        #expect(h.heard == ["Still full."])
    }

    /// Full mode, no MessageDisplay: the session is at the finals tier and says so once.
    @Test func noStreamMeansFinalsTierSaidOnce() {
        var h = started()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "First."]))
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "Second."]))
        h.drain()
        #expect(h.heard == ["Session 1, app, final replies only.", "First.", "Second."])
        #expect(h.state.sessions["A"]!.fidelity == .finals)
        h.claude(Hook.display("A", "Streams now.\n"))
        #expect(h.state.sessions["A"]!.fidelity == .full)
    }

    @Test func emptyStopTextIsNotQueued() {
        var h = started()
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": ""]))
        h.drain()
        #expect(h.heard.isEmpty && h.state.sessions["A"]!.fidelity == .full)
    }

    /// Esc stops that session, drops its queue and the rest of the turn.
    @Test func userInterruptCutsThatSessionOnly() {
        var h = started()
        h.claude(Hook.display("A", "a1.\na2.\nhalf\n", cwd: "/p/web"))
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/api"))
        h.finishCurrent()  // announcement; a1 plays
        let fx = h.claude(Hook.event("Interrupt", "A", cwd: "/p/web", ["source": "user"]))
        #expect(fx.contains(.stop(tier: .av)))
        #expect(h.state.sessions["A"]!.pending.isEmpty && h.state.sessions["A"]!.dropped == 2)
        h.claude(Hook.display("A", "late.\n", index: 1, final: true, cwd: "/p/web"))
        h.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "a1. a2. late."]))
        h.drain()
        #expect(h.heard == ["Session 1, web.", "Session 2, api.", "b1."])
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        h.claude(Hook.display("A", "Fresh.\n", turn: "t2", cwd: "/p/web"))
        h.drain()
        #expect(h.heard.suffix(2) == ["b1.", "Fresh."])
    }

    /// Esc before any batch: the first late batch is taken as the cut turn's
    /// and dropped; a batch of a different turn after it is read.
    @Test func interruptBeforeTheFirstBatch() {
        var h = started()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Interrupt", "A", ["source": "user"]))
        h.claude(Hook.display("A", "I'll start by.\n", turn: "t1"))
        #expect(h.state.sessions["A"]!.pending.isEmpty && h.state.inFlight == nil)
        h.claude(Hook.display("A", "Next turn.\n", turn: "t2"))
        h.drain()
        #expect(h.heard == ["Next turn."])
    }

    @Test func otherInterruptsOnlyCloseTheTurn() {
        var h = started()
        h.claude(Hook.display("A", "a1.\npartial\n"))
        let fx = h.claude(Hook.event("Interrupt", "A", ["source": "system"]))
        #expect(!fx.contains { if case .stop = $0 { true } else { false } })
        h.drain()
        #expect(h.heard == ["Session 1, app.", "a1.", "partial"])
    }

    @Test func subagentInterruptIsIgnored() {
        var h = started()
        h.claude(Hook.display("A", "a1.\na2.\n"))
        h.claude(Hook.event("Interrupt", "A", ["source": "user", "agent_id": "x"]))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "a1.", "a2."])
    }

    @Test func stopFailureSoundsAndNamesTheErrorKind() {
        var h = started()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        let fx = h.claude(Hook.event("StopFailure", "A", ["error": "rate_limit", "last_assistant_message": "API Error: 429"]))
        #expect(fx.contains(.earcon(.failure)))
        h.drain()
        #expect(h.heard == ["Session 1, app: rate limit."])
    }

    /// Subagent prose is dropped; a subagent's first event creates nothing.
    @Test func subagentProseIsDropped() {
        var h = started()
        h.claude(fixture("subagent-display"))
        #expect(h.state.sessions.isEmpty)
        h.claude(Hook.display("A", "Main.\n"))
        h.claude(Hook.display("A", "Sub.\n", message: "s1", final: true, agent: "x"))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "Main."])
    }

    /// SessionEnd: queued text still reads, then the number is freed and reused.
    @Test func endReadsQueuedThenFreesTheNumber() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n", cwd: "/p/one"))
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/two"))
        h.claude(Hook.display("C", "c1.\n", cwd: "/p/three"))
        h.claude(Hook.event("SessionEnd", "B", cwd: "/p/two"))
        h.drain()
        #expect(h.heard == ["Session 1, one.", "a1.", "Session 2, two.", "b1.", "Session 2 closed.",
                            "Session 3, three.", "c1."])
        h.claude(Hook.display("D", "d1.\n", cwd: "/p/four"))
        #expect(h.state.sessions["D"]!.number == 2)
    }

    @Test func silentSessionExpiresAfterTwoHours() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n"))
        h.drain()
        h.at += State.expiry - 10
        let rearm = h.send(.timer(.expire(session: "A")))
        #expect(h.state.sessions["A"] != nil)
        #expect(rearm.contains { if case let .after(s, .expire("A")) = $0 { s < 20 } else { false } })
        h.at += 20
        h.send(.timer(.expire(session: "A")))
        #expect(h.state.sessions["A"] == nil && h.heard.last == "a1.")
    }

    @Test func expiryWaitsForQueuedText() {
        var h = started()
        h.claude(Hook.display("A", "a1.\na2.\n"))
        h.at += State.expiry + 1
        h.send(.timer(.expire(session: "A")))
        #expect(h.state.sessions["A"] != nil)
    }

    @Test func sayIsSplitIntoSentences() {
        var h = started()
        h.send(.agent(.direct("One. Two `x`.")))
        h.drain()
        #expect(h.heard == ["One.", "Two x."])
        #expect(h.state.sessions[Event.directSession]!.number == nil)
    }
}

/// Defects found in review; each test failed before its fix.
@Suite struct ReviewFixTests {
    func started() -> Harness { .booted() }

    @Test func hookSessionNamedDirectNeverTouchesSay() {
        var h = started()
        h.send(.agent(.direct("Hi.")))
        h.claude(Hook.event("SessionEnd", "direct"))
        h.drain()
        #expect(h.heard == ["Hi."])
        #expect(h.state.sessions.values.filter { $0.number == nil }.count == 1)
    }

    @Test func newTurnIdFlushesTheHeldPartial() {
        var h = started()
        h.claude(Hook.display("A", "The bug is in\n"))
        h.claude(Hook.display("A", "Next.\n", message: "m2", turn: "t2"))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "The bug is in", "Next."])
    }

    @Test func returnAfterOtherSpeechIsAnnounced() {
        var h = started()
        h.claude(Hook.display("A", "a1.\n"))
        h.drain()
        h.send(.agent(.direct("Build done.")))
        h.drain()
        h.claude(Hook.display("A", "a2.\n", index: 1))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "a1.", "Build done.", "Session 1, app.", "a2."])
    }

    @Test func endOrInterruptOfUnknownSessionIsSilent() {
        var h = started()
        h.claude(Hook.event("SessionEnd", "ghost"))
        h.claude(Hook.event("Interrupt", "ghost2", ["source": "user"]))
        h.drain()
        #expect(h.heard.isEmpty && h.state.sessions.isEmpty)
    }

    @Test func resumedSessionIsNotClosed() {
        var h = started()
        h.claude(Hook.display("A", "a1.\na2.\n"))
        h.claude(Hook.event("SessionEnd", "A"))
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.drain()
        #expect(h.state.sessions["A"] != nil && !h.heard.contains("Session 1 closed."))
    }

    @Test func logNamesOnlyKnownEvents() {
        var h = started()
        let fx = h.claude(Hook.event("x\nforged speech-failed", "s"))
        #expect(fx.contains(.log("claude other")))
    }
}
