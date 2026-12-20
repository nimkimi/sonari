import Foundation
import Testing
@testable import SonariCore

/// Tests that kill the survivors of the M3 hand mutation pass (core).
@Suite struct M3MutationKillTests {
    static let question = "Question, session 1, web: Which paragraph? Option one: Paragraph 1. Option two: Paragraph 2. Choose by number."

    /// A harness whose startup line still plays, so nothing else is spoken yet.
    static func selfTesting() -> Harness {
        var h = Harness()
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        return h
    }

    // MARK: Decisions

    /// `decision` picks the ask that arrived first, whatever the session order.
    @Test func decisionPicksTheEarlierArrivedAsk() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "B", cwd: "/p/api"))
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        // Both messages stay open with no partial, so nothing is queued between the asks.
        h.claude(Hook.display("B", "Reading.\n", message: "mB", cwd: "/p/api"))
        h.claude(Hook.display("A", "Reading.\n", message: "mA", cwd: "/p/web"))
        h.claude(Hook.question("A", id: "qa", cwd: "/p/web"))
        h.claude(Hook.question("B", id: "qb", cwd: "/p/api"))
        let asks = h.state.sessions.values.flatMap(\.asks).map(\.seq)
        #expect(Set(asks).count == 2, "each ask has its own arrival number")
        let said = h.press(.decision)
        #expect(said?.hasPrefix("Question, session 2, web:") == true, "\(said ?? "")")
    }

    /// While hushed a new ask only sounds: its announcement is not queued.
    @Test func askWhileHushedIsNotQueued() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1. a2.\n", final: true, cwd: "/p/web"))
        h.press(.hush)
        let fx = h.claude(Hook.question("A", cwd: "/p/web"))
        #expect(fx.contains(.earcon(.needsYou)))
        #expect(h.state.sessions["A"]!.pending.isEmpty)
        h.drain()
        #expect(!h.heard.contains(Self.question))
        h.press(.jump)
        h.drain()
        #expect(h.heard.filter { $0 == Self.question }.count == 1, "offered once hush ends")
    }

    /// The prose that arrived while an ask was held is spoken before its announcement.
    @Test func lateProseComesBeforeAHeldAnnouncement() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Two options.\nPick", cwd: "/p/web"))
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.claude(Hook.display("A", " more words", index: 1, cwd: "/p/web"))
        let fired = h.fire(\.isAskHold)
        #expect(fired)
        h.drain()
        #expect(h.heard == ["Session 1, web.", "Two options.", "Pick", "more words", Self.question], "\(h.heard)")
    }

    /// A message's final batch releases the held announcement at once.
    @Test func finalBatchReleasesAHeldAsk() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Reading", cwd: "/p/web"))
        h.claude(Hook.question("A", cwd: "/p/web"))
        #expect(h.state.sessions["A"]!.asks[0].phase == .held)
        h.claude(Hook.display("A", " on.\n", index: 1, final: true, cwd: "/p/web"))
        let p = h.state.sessions["A"]!.asks[0]
        #expect(p.phase == .queued || p.phase == .announced, "queued without waiting for the hold timer")
    }

    /// A subagent's tool result never ends the notice that is still on screen.
    @Test func subagentResultKeepsANotice() {
        var h = Harness.booted()
        h.claude(Hook.notification("A"))
        h.drain()
        #expect(h.heard == ["Session 1, web needs you at the terminal."])
        h.claude(Hook.tool("PostToolUse", "A", "ls", agent: "sub"))
        h.claude(Hook.event("ElicitationResult", "A", cwd: "/p/web", ["mcp_server_name": "github", "agent_id": "sub"]))
        h.drain()
        #expect(h.asks("A") == ["notice"])
        #expect(!h.heard.contains { $0.contains("answered") })
    }

    @Test func numberWordsGoToTenThenDigits() {
        #expect(numberWord(1) == "one" && numberWord(10) == "ten" && numberWord(11) == "11")
    }

    // MARK: Adapter

    @Test func arrayToolInputIsCanonical() {
        #expect(ClaudeAdapter.canonical([2, 3]) == "[2,3]")
        guard case let .decision(ask) = ClaudeAdapter.events(Hook.event("PermissionRequest", "s",
            ["tool_name": "Bash", "tool_input": ["a", "b"]])).events.first?.kind else { Issue.record("none"); return }
        #expect(ask.key == Ask.permissionKey("Bash", #"["a","b"]"#) && ask.input == #"["a","b"]"#)
    }

    @Test func emptyToolNameMapsToNothing() {
        for name in ["PermissionRequest", "PostToolUse", "PostToolUseFailure", "PermissionDenied"] {
            #expect(ClaudeAdapter.events(Hook.event(name, "s", ["tool_name": "", "tool_use_id": "t", "tool_input": ["command": "ls"]]))
                .events.isEmpty, "\(name)")
        }
    }

    // MARK: Controls

    /// Hush does not requeue a cut ask line (it is announced again after hush ends); a cut receipt
    /// is not turn text, so it goes back; neither is counted dropped.
    @Test func hushRequeuesAReceiptButNotAnAskLine() {
        var h = Harness.booted()
        h.claude(Hook.question("A", cwd: "/p/web"))
        #expect(h.state.inFlight?.role == .ask("A", key: "q1"))
        h.press(.hush)
        #expect(h.state.sessions["A"]!.pending.isEmpty)
        #expect(h.state.sessions["A"]!.asks.map(\.phase) == [.idle])
        h.press(.jump)
        h.drain()
        #expect(h.heard.filter { $0 == Self.question }.count == 1, "spoken once, after the jump")

        var r = Harness.booted()
        r.claude(Hook.question("A", cwd: "/p/web"))
        r.drain()
        r.claude(Hook.answered("A", answer: "Paragraph 1", cwd: "/p/web"))
        #expect(r.state.inFlight?.role == .receipt("A"))
        r.press(.hush)
        #expect(r.state.sessions["A"]!.pending.map(\.kind) == [.receipt] && r.state.sessions["A"]!.dropped == 0 && r.state.hushDropped == 0)
    }

    /// A receipt hush cut is said after hush ends, not lost.
    @Test func aReceiptCutByHushIsSpokenAfterJump() {
        var h = Harness.booted()
        h.claude(Hook.permission("A"))
        h.drain()
        h.claude(Hook.tool("PostToolUse", "A"))
        #expect(h.state.inFlight?.text == "Session 1 allowed.")
        h.press(.hush)
        h.press(.jump)
        h.drain()
        #expect(h.heard.last == "Session 1 allowed.", "\(h.heard)")
    }

    /// A system notice hush cut is not lost either.
    @Test func aNoticeCutByHushIsSpokenAfterJump() {
        var h = Harness.booted()
        h.send(.notice("Shortcut control command S is taken."))
        #expect(h.state.inFlight?.role == .notice)
        h.press(.hush)
        h.press(.jump)
        h.drain()
        #expect(h.heard.last == "Shortcut control command S is taken.", "\(h.heard)")
    }

    /// While muted, asks of several sessions are read oldest first.
    @Test func mutedAsksAreAnnouncedOldestFirst() {
        var h = Harness.booted()
        h.press(.stop)  // "Muted." holds the voice
        h.claude(Hook.question("A", id: "qa", "First?", cwd: "/p/web"))
        h.claude(Hook.question("B", id: "qb", "Second?", cwd: "/p/api"))
        h.drain()
        #expect(h.heard.count == 3 && h.heard[1].contains("First?") && h.heard[2].contains("Second?"), "\(h.heard)")
    }

    /// `jump` reads an unannounced ask even in Alerts.
    @Test func jumpReadsAnAskInAlerts() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.drain()
        #expect(h.heard.isEmpty, "Alerts only sounds")
        h.press(.jump)
        h.drain()
        #expect(h.heard.contains(Self.question))
    }

    @Test func whereCountsOneQueuedSentence() {
        var h = Self.selfTesting()
        h.claude(Hook.display("A", "One.\n", final: true, cwd: "/p/web"))
        #expect(h.press(.where) == "Session 1, web: 1 queued.")
        h.claude(Hook.display("A", "Two.\n", message: "m2", final: true, cwd: "/p/web"))
        #expect(h.press(.where) == "Session 1, web: 2 queued.")
    }

    /// A control that cuts a notice does not lose it: it is said after the reply.
    @Test func cutNoticeIsSaidAgain() {
        var h = Harness.booted()
        h.send(.notice("Shortcut control command S is taken."))
        #expect(h.state.inFlight?.role == .notice)
        h.press(.back)
        h.drain()
        #expect(h.heard == ["Nothing to repeat.", "Shortcut control command S is taken."])
    }

    /// Two presses before the startup line ends: only the newest reply is said.
    @Test func newestReplyReplacesAWaitingOne() {
        var h = Self.selfTesting()
        h.press(.where)
        h.press(.back)
        #expect(h.state.replies.map(\.text) == ["Nothing to repeat."])
        h.drain()
        #expect(h.heard.last == "Nothing to repeat." && !h.heard.contains("No sessions."))
    }

    // MARK: Reducer

    /// The keep-alive holds for 20 minutes after the last activity, and not a moment longer.
    @Test func keepAliveHoldsTwentyMinutes() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        #expect(h.state.keepAlive)
        let last = h.state.lastActivity
        let (mid, _) = reduce(h.state, .timer(.keepAlive), at: last + 600)
        #expect(mid.keepAlive)
        let (almost, _) = reduce(h.state, .timer(.keepAlive), at: last + 1199.9)
        #expect(almost.keepAlive)
        let (done, fx) = reduce(h.state, .timer(.keepAlive), at: last + 1200)
        #expect(!done.keepAlive && fx.contains(.keepAlive(false)))
    }

    /// Each sentence the voice starts counts as activity, so a long queue keeps the output awake.
    @Test func speakingRefreshesTheKeepAlive() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1. a2. a3.\n", final: true, cwd: "/p/web"))
        let start = h.at
        h.at += 1000
        h.finishCurrent()  // "Session 1, web." ends; a1 starts
        h.at += 1000
        h.finishCurrent()  // a1 ends; a2 starts, 2,000 s after the last agent event
        #expect(h.at - start > State.keepAliveFor)
        #expect(h.state.keepAlive)
    }

    /// The ask announcement queued first goes first, not the session with the oldest text.
    @Test func keepGoingPicksTheOldestAskNotTheOldestText() {
        var h = Self.selfTesting()
        h.claude(Hook.display("A", "a1.\n", final: true, cwd: "/p/web"))
        h.claude(Hook.question("B", id: "qb", "Second?", cwd: "/p/api"))
        h.claude(Hook.question("A", id: "qa", "Third?", cwd: "/p/web"))
        h.finishCurrent()  // the startup line
        #expect(h.state.inFlight?.text.contains("Second?") == true, "\(h.state.inFlight?.text ?? "")")
    }

    // MARK: Hush counts

    /// A batch the hushed turn sees again is counted dropped once.
    @Test func hushCountsEachBatchOnce() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1. a2.\n", final: true, cwd: "/p/web"))
        h.press(.hush)
        let before = h.state.sessions["A"]!.dropped
        let batch = Hook.display("A", "x1. x2.\n", message: "m2", final: true, cwd: "/p/web")
        h.claude(batch)
        h.claude(batch)
        #expect(h.state.sessions["A"]!.dropped == before + 2)
        #expect(h.state.hushDropped == h.state.sessions["A"]!.dropped)
    }

    /// Hush, then a Stop whose text no batch streamed: its sentences are counted; streamed ones are not counted twice.
    @Test func hushedFinalCountsOnlyWhatWasNotStreamed() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        h.press(.hush)
        h.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "f1. f2."]))
        #expect(h.state.sessions["A"]!.dropped == 2 && h.state.hushDropped == 2)

        var s = Harness.booted()
        s.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        s.press(.hush)
        s.claude(Hook.display("A", "p1. p2.\n", final: true, cwd: "/p/web"))
        s.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "p1. p2."]))
        #expect(s.state.sessions["A"]!.dropped == 2, "the streamed text is counted once")

        var f = Harness.booted()
        f.state.mode = .finals
        f.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        f.press(.hush)
        f.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "f1. f2. f3."]))
        #expect(f.state.sessions["A"]!.dropped == 3, "a Finals turn's Stop text is counted too")
    }

    /// Finals: hush mid-turn; ten batches making five sentences and a Stop carrying the same five count five.
    @Test func finalsHushCountsTheReplyOnce() {
        var h = Harness.booted()
        h.state.mode = .finals
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        h.press(.hush)
        for i in 0..<10 {
            let last = i == 9
            h.claude(Hook.display("A", i % 2 == 0 ? "Part \(i / 2) begins" : " and ends.\n", index: i, final: last, cwd: "/p/web"))
        }
        h.claude(Hook.event("Stop", "A", cwd: "/p/web",
                            ["last_assistant_message": (0..<5).map { "Part \($0) begins and ends." }.joined(separator: " ")]))
        #expect(h.state.sessions["A"]!.dropped == 5 && h.state.hushDropped == 5, "\(h.state.hushDropped)")
        h.press(.jump)
        #expect(h.state.lastReply == "5 dropped. Nothing waiting.")
    }

    /// Full: a sentence split across two hushed batches counts once; a partial still open at Stop counts, and is not queued.
    @Test func hushCountsASplitSentenceOnce() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        h.press(.hush)
        h.claude(Hook.display("A", "One two", index: 0, cwd: "/p/web"))
        h.claude(Hook.display("A", " three. Four.\n", index: 1, final: true, cwd: "/p/web"))
        #expect(h.state.hushDropped == 2, "\(h.state.hushDropped)")
        h.claude(Hook.display("A", "Five. Six", message: "m2", index: 0, cwd: "/p/web"))
        h.claude(Hook.event("Stop", "A", cwd: "/p/web", ["last_assistant_message": "One two three. Four. Five. Six"]))
        #expect(h.state.sessions["A"]!.dropped == 4 && h.state.hushDropped == 4, "\(h.state.hushDropped)")
        #expect(h.state.sessions["A"]!.pending.isEmpty)
    }
}
