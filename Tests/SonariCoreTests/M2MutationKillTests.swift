import Testing
@testable import SonariCore

/// Tests that kill the survivors of the M2 hand mutation pass.
@Suite struct M2MutationKillTests {
    @Test(arguments: [
        ("###### deep", "deep"), ("+ plus item", "plus item"), ("1) item", "1, item"), ("***x***", "x"),
        ("foo_bar_ baz", "foo_bar_ baz"), ("a _b_c", "a _b_c"), ("| a |   | b |", "a, b"), ("`` x", "x"),
        ("  | a | b |", "a, b"), ("a  b", "a b"), ("a\tb", "a b"), ("**a *b* c**", "a b c"),
    ])
    func normalizerEdges(_ input: String, _ expected: String) {
        #expect(Text.normalize(input) == expected)
    }

    @Test func twoDashesIsNotASeparator() { #expect(!Text.isTableSeparator("|--|--|")) }

    @Test func assemblerEdges() {
        #expect(Assembler.sentences(in: "Intro\n+ item\n") == ["Intro", "item"])
        #expect(Assembler.sentences(in: "``` swift\nx\n```\n") == ["1-line swift code block"])
        #expect(Assembler.sentences(in: "a\n---\nb.\n") == ["a b."])
        #expect(Assembler.sentences(in: "He said “hi.” Then left.\n") == ["He said “hi.”", "Then left."])
        #expect(Assembler.sentences(in: "[See this.] Next.\n") == ["[See this.]", "Next."])
        var a = Assembler()
        #expect(a.feed("Hello there\n\nNext one\n", final: false) == ["Hello there"])
        var b = Assembler()
        #expect(b.feed("One. Two\n", final: false) == ["One."])
        #expect(b.flush() == ["Two"])
    }

    @Test func adapterDefaults() {
        let md = ClaudeAdapter.events(Hook.event("MessageDisplay", "s")).events
        #expect(md.map(\.kind) == [.prose(text: "", turn: nil, message: "", index: 0, final: true)])
        #expect(ClaudeAdapter.events(Hook.event("Stop", "s")).events.first?.kind
            == .final(""))
        #expect(ClaudeAdapter.events(Hook.event("StopFailure", "s")).events.map(\.kind) == [.status(.error("unknown"))])
        let (_, fx, _) = handleClaude(State(), Hook.event("Stop", "s"), child: true, at: 0)
        #expect(fx == [.log("claude Stop child")])
    }

    @Test func expiryBoundaryAndFloor() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        #expect(h.effects.contains(.after(seconds: 7200, .expire(session: "A"))))
        h.drain()
        let last = h.state.sessions["A"]!.lastEvent
        h.at = last + 5000
        h.send(.timer(.expire(session: "A")))
        #expect(h.state.sessions["A"] != nil)
        h.at = last + 7199.5
        let fx = h.send(.timer(.expire(session: "A")))
        #expect(fx.contains(.after(seconds: 1, .expire(session: "A"))))
        h.at = last + 7200
        h.send(.timer(.expire(session: "A")))
        #expect(h.state.sessions["A"] == nil)
    }

    @Test func graceIsTwoAndAHalfSecondsAndTokensDiffer() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.finishCurrent()
        let fx = h.send(.speech(.finished(words: nil), utterance: h.state.inFlight!.id))
        #expect(fx.contains { if case .after(2.5, .grace) = $0 { true } else { false } })
        var g = Harness.booted()
        g.claude(Hook.event("UserPromptSubmit", "A"))
        let first = g.state.grace!
        g.claude(Hook.event("UserPromptSubmit", "A"))
        #expect(g.state.grace != first)
        g.send(.timer(.grace(first)))
        #expect(g.state.grace != nil)
    }

    @Test func failedAnnouncementIsNotADroppedItem() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.send(.speech(.failed, utterance: h.state.inFlight!.id))
        #expect(h.state.sessions["A"]!.dropped == 0)
    }

    @Test func failureOfTheLastItemKeepsTheGrace() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.finishCurrent()  // announcement
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/b"))
        h.send(.speech(.failed, utterance: h.state.inFlight!.id))
        h.finishCurrent()  // "Speech failed."
        #expect(h.state.inFlight == nil && h.state.grace != nil)
    }

    @Test func escKeepsTheGraceBeforeAnotherSessionSpeaks() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.finishCurrent()
        h.claude(Hook.display("B", "b1.\n", cwd: "/p/b"))
        h.claude(Hook.event("Interrupt", "A", ["source": "user"]))
        #expect(h.state.inFlight == nil && h.state.grace != nil)
    }

    @Test func endedSessionClosesOnlyAfterItsLastItem() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.finishCurrent()  // announcement; a1 plays
        h.claude(Hook.event("SessionEnd", "A"))
        #expect(h.state.sessions["A"] != nil)
        h.finishCurrent()
        #expect(h.state.sessions["A"] == nil && h.state.speaker == nil && h.state.heardFrom == nil)
        #expect(h.state.inFlight?.text == "Session 1 closed.")
    }

    /// A silent expiry speaks nothing, so only `remove` forgets who was heard.
    @Test func sessionBackAfterExpiryIsAnnouncedAgain() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.drain()
        h.at += State.expiry
        h.send(.timer(.expire(session: "A")))
        h.claude(Hook.display("A", "back.\n"))
        h.drain()
        #expect(h.heard.suffix(2) == ["Session 1, app.", "back."])
    }

    /// A Stop hook that blocks makes Claude go on in the same turn and Stop
    /// again: the streamed reply is not read a second time.
    @Test func secondStopOfTheSameTurnIsNotReadAgain() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.display("A", "All tests pass.\n", final: true))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "All tests pass."]))
        h.claude(Hook.display("A", "All tests pass.\n", final: true))  // a batch sent again
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "All tests pass."]))
        h.drain()
        #expect(h.heard == ["All tests pass."])
    }

    /// A long paragraph with no sentence end must not be rescanned per line.
    @Test func longUnpunctuatedParagraphStaysLinear() {
        var a = Assembler()
        let line = String(repeating: "word ", count: 20) + "\n"
        let clock = ContinuousClock()
        let t = clock.measure { for _ in 0..<2_000 { _ = a.feed(line, final: false) } }
        #expect(t < .milliseconds(400), "\(t)")
        #expect(a.flush().first?.count == 2_000 * 100 - 1)
    }

    @Test func escBeforeProseThenStopReadsNothing() {
        for mode in [Mode.full, .finals] {
            var h = Harness()
            h.state = State(mode: mode)
            h.boot()
            h.claude(Hook.event("UserPromptSubmit", "A"))
            h.claude(Hook.event("Interrupt", "A", ["source": "user"]))
            h.claude(Hook.event("Stop", "A", ["last_assistant_message": "Cut reply."]))
            h.drain()
            #expect(h.heard.isEmpty, "\(mode)")
        }
    }

    @Test func escDuringAnAnnouncementDropsOnlyQueuedItems() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\na2.\n"))
        #expect(h.state.inFlight?.role == .announce("A"))
        h.claude(Hook.event("Interrupt", "A", ["source": "user"]))
        #expect(h.state.sessions["A"]!.dropped == 2)
    }

    @Test func subagentStopTextIsNotRead() {
        var h = Harness()
        h.state = State(mode: .finals)
        h.boot()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "Sub says.", "agent_id": "x"]))
        h.drain()
        #expect(h.heard.isEmpty)
    }

    @Test func missingEventNameIsOther() {
        let (name, events) = ClaudeAdapter.events(Hook.body(["session_id": "s"]))
        #expect(name == "other" && events.isEmpty)
    }

    @Test func expiryAtExactlyTwoHours() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n"))
        h.drain()
        let (s, _) = reduce(h.state, .timer(.expire(session: "A")), at: h.state.sessions["A"]!.lastEvent + State.expiry)
        #expect(s.sessions["A"] == nil)
    }

    @Test func statusShowsTheMode() {
        let r = StatusReport(state: State(mode: .alerts), version: "v")
        #expect(r.mode == "alerts" && r.text.contains("Mode alerts, 200 wpm."))
    }
}
