import Foundation
import Testing
@testable import SonariCore

extension Harness {
    /// A control press; returns the reply it spoke (or queued behind a self-test).
    @discardableResult
    mutating func press(_ verb: Verb) -> String? {
        let fx = send(.control(verb))
        for case let .speak(id, text, _) in fx where state.inFlight?.id == id { return text }
        return state.replies.last?.text
    }
}

@Suite struct RegistryTests {
    @Test func defaultsAreAsDocumented() {
        #expect(Control.all.map(\.name) == ["hush", "stop", "back", "skip", "replay", "jump", "decision", "where",
                                            "faster", "slower", "mode"])
        #expect(Control.all.map(\.chord) == ["ctrl+cmd+s", "ctrl+cmd+m", "ctrl+cmd+left", "ctrl+cmd+right", "ctrl+cmd+up",
                                             "ctrl+cmd+j", "ctrl+cmd+d", "ctrl+cmd+w", "ctrl+cmd+=", "ctrl+cmd+-", "ctrl+cmd+v"])
        #expect(Control.all.map(\.verb) == [.hush, .stop, .back, .skip, .replay, .jump, .decision, .where, .rateUp, .rateDown,
                                            .mode(nil)])
        #expect(Control.verb("repeat") == nil, "⌃⌘R and repeat are gone")
    }

    @Test func chordParsing() {
        #expect(Chord.parse("ctrl+cmd+s") == Chord(modifiers: [.ctrl, .cmd], key: "s"))
        #expect(Chord.parse("Ctrl+Opt+Shift+F1") == Chord(modifiers: [.ctrl, .opt, .shift], key: "f1"))
        #expect(Chord.parse("control+option+command+=") == Chord(modifiers: [.ctrl, .opt, .cmd], key: "="))
        #expect(Chord.parse("ctrl+cmd+-")?.key == "-")
        #expect(Chord.parse("alt+7") == Chord(modifiers: [.opt], key: "7"))
        for bad in ["", "s", "ctrl+cmd", "ctrl+cmd+s+t", "ctrl+cmd+f21", "ctrl+cmd+f0", "hyper+s", "ctrl+cmd+ß", "ctrl++s"] {
            #expect(Chord.parse(bad) == nil, "\(bad)")
        }
        #expect(Chord.parse("ctrl+cmd+s")!.spoken == "control command S")
        #expect(Chord.parse("shift+cmd+opt+ctrl+=")!.spoken == "control option shift command equals")
        #expect(Chord.parse("ctrl+-")!.spoken == "control minus")
        #expect(Chord.parse("ctrl+f12")!.spoken == "control F12")
        #expect(Chord.parse("ctrl+cmd+Left") == Chord(modifiers: [.ctrl, .cmd], key: "left"))
        #expect(Chord.parse("ctrl+cmd+left")!.spoken == "control command left arrow")
        #expect(Chord.parse("ctrl+cmd+right")!.spoken == "control command right arrow")
        #expect(Chord.parse("ctrl+cmd+up")!.spoken == "control command up arrow")
    }

    /// Config `keys` override by name; an invalid or empty override binds nothing.
    @Test func overrides() {
        let chords = Control.chords(["hush": "ctrl+opt+shift+f1", "stop": "nonsense", "jump": ""])
        #expect(chords.count == Control.all.count)
        #expect(chords[0].chord == Chord(modifiers: [.ctrl, .opt, .shift], key: "f1"))
        #expect(chords[1].chord == nil && chords[5].chord == nil)
        #expect(chords[2].chord == Chord.parse("ctrl+cmd+left"))
    }

    @Test func wordsAndValues() {
        #expect(Control.verb("hush") == .hush)
        #expect(Control.verb("where") == .where)
        #expect(Control.verb("faster") == .rateUp)
        #expect(Control.verb("rate", value: "250") == .rate(250))
        #expect(Control.verb("rate", value: "fast") == nil)
        #expect(Control.verb("rate") == nil)
        #expect(Control.verb("mode") == .mode(nil))
        #expect(Control.verb("mode", value: "Finals") == .mode(.finals))
        #expect(Control.verb("mode", value: "loud") == nil)
        #expect(Control.verb("voice") == nil)
    }
}

@Suite struct ControlTests {
    /// A booted harness with session A speaking its first sentence ("a1.").
    func speaking(_ text: String = "a1. a2. a3.\n") -> Harness {
        var h = Harness.booted()
        h.claude(Hook.display("A", text, final: true, cwd: "/p/web"))
        h.finishCurrent()  // "Session 1, web."
        h.heard.removeAll()
        return h
    }

    /// Every verb answers with a sentence, in every state.
    @Test func everyVerbReplies() {
        let verbs = Control.all.map(\.verb) + [.rate(300), .mode(.alerts)]
        var states: [(String, Harness)] = [("empty", .booted()), ("speaking", speaking())]
        var hushed = speaking(); hushed.press(.hush); hushed.drain(); states.append(("hushed", hushed))
        var muted = speaking(); muted.press(.stop); muted.drain(); states.append(("muted", muted))
        var asked = speaking(); asked.claude(Hook.question("B", cwd: "/p/api")); states.append(("ask", asked))
        var both = asked; both.press(.hush); both.press(.stop); states.append(("hushed+muted", both))
        for (name, h) in states {
            for v in verbs {
                var g = h
                let reply = g.press(v)
                #expect(reply.map { !$0.isEmpty } == true, "\(name) \(v)")
                #expect(g.state.inFlight?.text == reply, "\(name) \(v): the reply plays now")
            }
        }
    }

    /// The shell answers `/ctl` with the reply sentence, also when it waits its turn to play.
    @Test func lastReplyIsTheSentenceTheVerbAnswered() {
        var h = Harness()  // not booted: the reply waits behind nothing, nothing plays yet
        #expect(h.state.lastReply == nil)
        h.press(.rate(250))
        #expect(h.state.lastReply == "250.")
        h.press(.mode(.alerts))
        #expect(h.state.lastReply == "Alerts.")
        h.send(.agent(.direct("hello")))
        #expect(h.state.lastReply == "Alerts.", "only a verb sets it")
    }

    /// A reply preempts; the cut sentence goes back to the head of its queue.
    @Test func replyPreemptsAndNothingIsLost() {
        var h = speaking()
        #expect(h.state.inFlight?.text == "a1.")
        let fx = h.send(.control(.where))
        #expect(fx.contains { if case .stop = $0 { true } else { false } })
        h.drain()
        #expect(h.heard == ["Session 1, web: speaking, 2 queued.", "Session 1, web.", "a1.", "a2.", "a3."])
    }

    /// Stop now, drop the speaker's queue and the rest of its turn, counted.
    @Test func hush() {
        var h = speaking()
        #expect(h.press(.hush) == "Stopped.")
        #expect(h.state.hushed && h.state.hushedSession == "A")
        #expect(h.state.sessions["A"]!.dropped == 3)
        h.claude(Hook.display("A", "a4. a5.\n", message: "m2", final: true, cwd: "/p/web"))
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.claude(Hook.question("B", cwd: "/p/api"))
        h.drain()
        #expect(h.heard == ["Stopped."])
        #expect(h.state.sessions["A"]!.dropped == 5)
        #expect(h.needsYou == 1, "a new ask only sounds")
        #expect(h.press(.hush) == "Quiet.")
    }

    /// Jump and decision end hush; back, skip, replay, where and rate do not.
    @Test func hushEndsOnlyByItsExits() {
        for v in [Verb.back, .skip, .replay, .where, .rateUp, .rate(150), .mode(.full)] {
            var h = speaking(); h.press(.hush); h.press(v)
            #expect(h.state.hushed, "\(v)")
        }
        for v in [Verb.jump, .decision] {
            var h = speaking(); h.press(.hush); h.press(v)
            #expect(!h.state.hushed, "\(v)")
        }
    }

    /// A submit in the hushed session, or in one whose last Stop had no background work.
    @Test func hushEndsOnSubmit() {
        var h = speaking(); h.press(.hush)
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        #expect(!h.state.hushed)

        var g = speaking()
        g.claude(fixture("stop"))  // session 2, with background tasks
        g.press(.hush)
        g.claude(fixture("user-prompt-submit"))
        #expect(g.state.hushed, "a session with background work can submit on its own")
        g.claude(Hook.event("Stop", "C", cwd: "/p/cli", ["background_tasks": [Any]()]))
        g.claude(Hook.event("UserPromptSubmit", "C", cwd: "/p/cli"))
        #expect(!g.state.hushed)
    }

    /// After hush ends, the asks that arrived during it are announced.
    @Test func asksHeldByHushAreAnnouncedAfter() {
        var h = speaking()
        h.press(.hush)
        h.claude(Hook.question("B", cwd: "/p/api"))
        h.drain()
        h.press(.jump)
        h.drain()
        #expect(h.heard.contains { $0.hasPrefix("Question, session 2, api") })
    }

    /// Mute stops now; text accrues; asks still announce; unmute replays in order.
    @Test func muteAccruesAndReplaysInOrder() {
        var h = speaking()
        #expect(h.press(.stop) == "Muted.")
        h.claude(Hook.display("B", "b1. b2.\n", final: true, cwd: "/p/api"))
        h.claude(Hook.permission("C", cwd: "/p/cli"))
        h.drain()
        #expect(h.heard == ["Muted.", "Permission, session 3, cli: Bash, rm -rf build. Answer at the terminal."])
        #expect(h.press(.stop) == "Unmuted, 5 unread in 2 sessions.")
        h.drain()
        #expect(Array(h.heard.dropFirst(2)) == ["Unmuted, 5 unread in 2 sessions.", "Session 1, web.", "a1.", "a2.", "a3.",
                                                "Session 2, api.", "b1.", "b2."])
        var e = Harness.booted()
        e.press(.stop)
        #expect(e.press(.stop) == "Unmuted.")
        var one = speaking("a1. a2.\n")
        one.press(.stop)
        #expect(one.press(.stop) == "Unmuted, 2 unread in 1 session.")
    }

    /// At most 2,000 sentences accrue per session; the overflow is dropped and counted.
    @Test func muteCap() {
        var h = Harness.booted()
        h.press(.stop)
        h.drain()
        h.claude(Hook.display("A", String(repeating: "x. ", count: 2_003) + "\n", final: true))
        #expect(h.state.sessions["A"]!.pending.count == State.muteCap)
        #expect(h.state.sessions["A"]!.dropped == 3)
    }

    /// jump: the next session after the speaker with text or an unannounced ask, wrapping.
    @Test func jump() {
        var h = Harness.booted()
        #expect(h.press(.jump) == "Nothing waiting.")
        h.drain()
        h.claude(Hook.display("A", "a1. a2.\n", final: true, cwd: "/p/web"))
        h.finishCurrent()  // announcement
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.claude(Hook.display("C", "c1.\n", final: true, cwd: "/p/cli"))
        #expect(h.press(.jump) == "Session 2, api.")
        h.finishCurrent()
        #expect(h.state.inFlight?.text == "b1.")
        h.finishCurrent()
        #expect(h.press(.jump) == "Session 3, cli.")
        h.finishCurrent()
        h.finishCurrent()
        #expect(h.press(.jump) == "Session 1, web.", "wraps")
        h.drain()
        #expect(h.heard.suffix(3) == ["Session 1, web.", "a1.", "a2."])
    }

    /// decision: the oldest unannounced ask, else the newest pending one; Alerts too.
    @Test func decision() {
        var h = Harness.booted()
        #expect(h.press(.decision) == "No decision waiting.")
        h.state.mode = .alerts
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.claude(Hook.permission("B", cwd: "/p/api"))
        h.drain()
        #expect(h.press(.decision)?.hasPrefix("Question, session 1, web") == true)
        h.drain()
        #expect(h.press(.decision)?.hasPrefix("Permission, session 2, api") == true)
        h.drain()
        #expect(h.press(.decision)?.hasPrefix("Permission, session 2, api") == true, "newest pending")
        h.drain()
        h.claude(Hook.tool("PostToolUse", "B", cwd: "/p/api"))
        h.drain()
        #expect(h.heard.last == "Session 2 allowed.")
    }

    @Test func whereDigest() {
        var h = Harness.booted()
        #expect(h.press(.where) == "No sessions.")
        h.drain()
        h.claude(Hook.display("A", "a1. a2. a3. a4.\n", final: true, cwd: "/p/web"))
        h.finishCurrent()
        h.state.mode = .alerts
        h.claude(Hook.question("B", cwd: "/p/api"))
        h.claude(fixture("stop"))
        #expect(h.press(.where) == "Session 1, web: speaking, 3 queued. Session 2, api: question waiting. "
                                    + "Session 3, web: paused on background work.")
        h.finishCurrent()
        h.press(.hush)
        h.press(.stop)
        #expect(h.press(.where)?.hasSuffix("Hushed. Muted.") == true)
    }

    @Test func rate() {
        var h = Harness.booted()
        #expect(h.state.rate == 200)
        let fx = h.send(.control(.rateUp))
        #expect(fx.contains(.setRate(225)) && h.state.replies.isEmpty && h.state.inFlight?.text == "225.")
        #expect(h.press(.rateDown) == "200.")
        #expect(h.press(.rate(999)) == "400.")
        #expect(h.press(.rateUp) == "400.")
        #expect(h.press(.rate(10)) == "100.")
        #expect(h.press(.rateDown) == "100.")
    }

    /// mode: next or given, from each session's next turn.
    @Test func mode() {
        var h = Harness.booted()
        let fx = h.send(.control(.mode(nil)))
        #expect(fx.contains(.setMode(.finals)) && h.state.inFlight?.text == "Finals.")
        #expect(h.press(.mode(nil)) == "Alerts.")
        #expect(h.press(.mode(nil)) == "Full.")
        h.claude(Hook.event("UserPromptSubmit", "A"))
        #expect(h.press(.mode(.finals)) == "Finals.")
        #expect(h.state.sessions["A"]!.turn.mode == .full)
        h.claude(Hook.event("UserPromptSubmit", "A"))
        #expect(h.state.sessions["A"]!.turn.mode == .finals)
    }

    /// A reply never cuts the startup self-test; it waits for it.
    @Test func replyWaitsForTheSelfTest() {
        var h = Harness()
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        let fx = h.send(.control(.where))
        #expect(!fx.contains { if case .stop = $0 { true } else { false } })
        h.drain()
        #expect(h.heard.last == "No sessions.")
    }
}

@Suite struct StatusM3Tests {
    @Test func hushMuteRateAsksAndBackground() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.claude(fixture("stop"))
        h.press(.rate(250))
        h.press(.hush)
        h.press(.stop)
        let r = StatusReport(state: h.state, version: "v")
        #expect(r.hushed && r.muted && r.rate == 250)
        #expect(r.sessions.map(\.asks) == [["question"], []] && r.sessions.map(\.background) == [false, true])
        #expect(r.text.contains("Mode alerts, 250 wpm. Speaking. Hushed. Muted."))
        #expect(r.text.contains("Session 1, web (full): 0 queued, 0 spoken, question waiting"))
        #expect(r.text.contains("Session 2, web (full): 0 queued, 0 spoken, paused on background work"))
        let back = try? JSONDecoder().decode(StatusReport.self, from: JSONEncoder().encode(r))
        #expect(back == r)
    }

    @Test func versionIsOnePointOh() {
        #expect(Identity.version == "1.0.0")
    }
}

@Suite struct ControlAskEdgeTests {
    /// A `decision` answer cut by another press is announced again, never lost.
    @Test func cutDecisionIsAnnouncedAgain() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.press(.decision)
        h.press(.where)
        h.drain()
        let q = "Question, session 1, web: Which paragraph? Option one: Paragraph 1. Option two: Paragraph 2. Choose by number."
        #expect(h.heard.last == q)
        let p = h.state.sessions["A"]!.asks[0]
        #expect(p.phase == .announced)
    }

    /// `jump` to a session whose ask is still held announces it once.
    @Test func jumpOnAHeldAskAnnouncesItOnce() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Partial", cwd: "/p/web"))
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.press(.jump)
        h.drain()
        #expect(h.heard.filter { $0.hasPrefix("Question") }.count == 1)
    }
}

extension ControlAskEdgeTests {
    /// A cut announcement of an ask that already ended leaves a new ask with the same key alone.
    @Test func cutOfAnEndedAskLeavesItsSuccessorQueued() {
        var h = Harness.booted()
        h.claude(Hook.permission("A"))
        #expect(h.state.inFlight?.text.hasPrefix("Permission") == true)
        h.claude(Hook.tool("PostToolUse", "A"))
        h.claude(Hook.permission("A"))
        h.press(.where)
        let q = h.state.sessions["A"]!
        #expect(q.asks.count == 1 && q.asks[0].phase == .queued && q.pending.filter { $0.ask != nil }.count == 1)
    }
}
