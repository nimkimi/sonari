import Testing
@testable import SonariCore

@Suite struct ReducerTests {
    let testVoice: VoicePlan = VoiceResolver.plan(for: "Test Voice", voices: [
        VoiceEntry(tier: .av, name: "Test Voice", identifier: "com.example.test-voice-premium"),
        VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice"),
    ])

    @Test func sayIntoIdleSpeaksAtOnce() {
        var h = Harness()
        h.boot()
        let fx = h.send(.say("direct", "Hello."))
        #expect(fx.contains(.speak(utterance: 2, text: "Hello.", tier: .av)))
    }

    @Test func secondSayWaitsForFirst() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "One."))
        let fx = h.send(.say("a", "Two."))
        #expect(!fx.contains { if case .speak = $0 { true } else { false } })
        h.drain()
        #expect(h.heard == ["One.", "Two."])
    }

    @Test func duplicateKeyIsDroppedOnce() {
        var h = Harness()
        h.boot()
        h.claude(Hook.display("a", "One.\n"))
        h.claude(Hook.display("a", "One.\n"))
        h.claude(Hook.display("b", "Other.\n", cwd: "/p/b"))
        h.drain()
        #expect(h.heard == ["Session 1, app.", "One.", "Session 2, b.", "Other."])
        #expect(h.state.duplicates == 1)
    }

    @Test func speakerKeepsVoiceWhileItHasText() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "a1"))
        h.send(.say("b", "b1"))
        h.send(.say("a", "a2"))
        h.drain()
        #expect(h.heard == ["a1", "a2", "b1"])
    }

    @Test func nextSpeakerIsOldestUnheard() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "a1"))
        h.send(.say("c", "c1"))
        h.send(.say("b", "b1"))
        h.drain()
        #expect(h.heard == ["a1", "c1", "b1"])
    }

    @Test func lateCallbackIsIgnored() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "a1"))
        let fx = h.send(.speech(.finished(words: nil), utterance: 1))
        #expect(fx == [.log("late-callback")])
        #expect(h.state.inFlight?.text == "a1")
    }

    @Test func startupLineNamesVoiceAndEngine() {
        var h = Harness()
        let fx = h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        #expect(fx.first == .speak(utterance: 1, text: "Sonari ready, Test Voice, modern engine.", tier: .av))
        #expect(fx.contains(.after(seconds: 2, .startDeadline(utterance: 1))))
    }

    @Test func noStartSignalStepsDownAndRetriesStartupLine() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        let fx = h.send(.timer(.startDeadline(utterance: 1)))
        #expect(fx.contains(.stop(tier: .av)))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, Test Voice, say engine.", tier: .say)))
        #expect(h.state.tier == .say)
    }

    @Test func startedBeforeDeadlineKeepsTier() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.send(.speech(.started, utterance: 1))
        let fx = h.send(.timer(.startDeadline(utterance: 1)))
        #expect(fx.isEmpty)
        h.at += 2
        h.send(.speech(.finished(words: 6), utterance: 1))
        #expect(h.state.tier == .av)
        #expect(h.effects.contains(.settled(.av)))
    }

    /// An engine that reports one word callback and finishes early has
    /// played no audio (NSSpeechSynthesizer did, so it serves only Siri voices). Too few words steps down.
    @Test func silentEngineWithTooFewWordsStepsDown() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.send(.speech(.started, utterance: 1))
        let fx = h.send(.speech(.finished(words: 1), utterance: 1))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, Test Voice, say engine.", tier: .say)))
    }

    @Test func silentSiriEngineStepsDownToAV() {
        var h = Harness()
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: [], hiddenSystemVoice: "siri"), startTier: nil, speak: true))
        h.send(.speech(.started, utterance: 1))
        let fx = h.send(.speech(.finished(words: 0), utterance: 1))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, system voice, modern engine.", tier: .av)))
    }

    /// A finish faster than any real reading played no audio (NS "finished"
    /// the 6-word startup line in 42 ms, 2026-12-19).
    @Test func finishFasterThanAnyRealReadingStepsDown() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.at += 0.4  // engine start-up lag does not count as reading
        h.send(.speech(.started, utterance: 1))
        h.at += 0.03
        let fx = h.send(.speech(.finished(words: 6), utterance: 1))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, Test Voice, say engine.", tier: .say)))
    }

    /// Half the fastest rate (400 wpm) is the floor: 6 words need 0.45 s.
    @Test func finishAtAPlausiblePaceKeepsTheTier() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.at += 0.4
        h.send(.speech(.finished(words: 6), utterance: 1))
        #expect(h.state.tier == .av)
        var g = Harness()
        g.send(.boot(plan: testVoice, startTier: nil, speak: true))
        g.at += 0.3
        g.send(.speech(.finished(words: 6), utterance: 1))
        #expect(g.state.tier == .say)
    }

    @Test func halfTheWordsIsEnough() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.send(.speech(.started, utterance: 1))
        // "Sonari ready, Test Voice, modern engine." has 6 words.
        h.at += 2
        h.send(.speech(.finished(words: 3), utterance: 1))
        #expect(h.state.tier == .av)
    }

    @Test func deadlineAtFloorSettles() {
        var h = Harness()
        let sayOnly = VoiceResolver.plan(for: "Test Voice", voices: [VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice")])
        h.send(.boot(plan: sayOnly, startTier: nil, speak: true))
        let fx = h.send(.timer(.startDeadline(utterance: 1)))
        #expect(fx.contains(.settled(.say)))
        #expect(h.state.inFlight == nil)
    }

    @Test func staleDeadlineIsIgnored() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.finishCurrent(words: 6)
        h.send(.say("a", "a1"))
        let fx = h.send(.timer(.startDeadline(utterance: 1)))
        #expect(fx.isEmpty)
        #expect(h.state.inFlight?.text == "a1")
    }

    @Test func failureSoundsStepsDownAndSaysSoOnce() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        h.finishCurrent(words: 6)
        h.heard.removeAll()
        h.send(.say("a", "a1"))
        h.send(.say("a", "a2"))
        let fx = h.send(.speech(.failed, utterance: 2))
        #expect(fx.contains(.earcon(.failure)))
        #expect(fx.contains(.speak(utterance: 3, text: "Speech failed.", tier: .say)))
        h.drain()
        #expect(h.heard == ["Speech failed.", "a2"])
        #expect(h.state.sessions["a"]?.dropped == 1)
    }

    @Test func failingFailureLineIsNotRepeated() {
        var h = Harness()
        let sayOnly = VoiceResolver.plan(for: "Test Voice", voices: [VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice")])
        h.send(.boot(plan: sayOnly, startTier: nil, speak: true))
        h.finishCurrent()
        h.send(.say("a", "a1"))
        h.send(.speech(.failed, utterance: 2))
        let fx = h.send(.speech(.failed, utterance: 3))
        #expect(!fx.contains { if case .speak = $0 { true } else { false } })
        #expect(h.state.notices.isEmpty)
    }

    /// Only the notice's role, never its wording, stops a repeat: a user who
    /// says "Speech failed." still hears a real failure announced.
    @Test func userTextMatchingTheNoticeStillGetsANotice() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "Speech failed."))
        let fx = h.send(.speech(.failed, utterance: 2))
        #expect(fx.contains(.speak(utterance: 3, text: "Speech failed.", tier: .say)))
    }

    @Test func bootWithoutSpeakingUsesStampedTier() {
        var h = Harness()
        let fx = h.send(.boot(plan: testVoice, startTier: .say, speak: false))
        #expect(fx == [.settled(.say)])
        #expect(h.state.inFlight == nil)
    }

    @Test func stampedTierOutsidePlanIsIgnored() {
        var h = Harness()
        let sayOnly = VoiceResolver.plan(for: "Test Voice", voices: [VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice")])
        h.send(.boot(plan: sayOnly, startTier: .av, speak: false))
        #expect(h.state.tier == .say)
    }

    @Test func textArrivingDuringSelfTestWaits() {
        var h = Harness()
        h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        let fx = h.send(.say("a", "a1"))
        #expect(fx.isEmpty)
        h.drain()
        #expect(h.heard.last == "a1")
    }

    /// A voice change while something plays waits; it never cuts.
    @Test func rebootWhileSpeakingWaitsForTheVoice() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "a1"))
        h.send(.say("a", "a2"))
        let fx = h.send(.boot(plan: testVoice, startTier: nil, speak: true))
        #expect(fx.isEmpty)
        #expect(h.state.inFlight?.text == "a1")
        h.drain()
        #expect(h.heard == ["a1", "Sonari ready, Test Voice, modern engine.", "a2"])
    }

    /// An engine that never finishes (a hung `say`, a silent cancel) must not
    /// hold the voice forever: the finish deadline fails the utterance.
    @Test func hungUtteranceFailsAtFinishDeadline() {
        var h = Harness()
        h.boot(testVoice)
        h.heard.removeAll()
        let fx = h.send(.say("a", "one two three"))
        let deadline = State.finishDeadline(for: "one two three")
        #expect(fx.contains(.after(seconds: deadline, .finishDeadline(utterance: 2))))
        h.send(.say("a", "next"))
        h.send(.speech(.started, utterance: 2))
        let out = h.send(.timer(.finishDeadline(utterance: 2)))
        #expect(out.contains(.stop(tier: .av)))
        #expect(out.contains(.earcon(.failure)))
        h.drain()
        #expect(h.heard == ["Speech failed.", "next"])
        #expect(h.state.sessions["a"]?.dropped == 1)
    }

    @Test func finishedUtteranceIgnoresItsDeadline() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "x"))
        h.finishCurrent()
        h.send(.say("a", "y"))
        let fx = h.send(.timer(.finishDeadline(utterance: 2)))
        #expect(fx.isEmpty)
        #expect(h.state.inFlight?.text == "y")
    }

    /// Measured with `say -r 100` (Test Voice): a 40-char hash, one "word", takes
    /// 10.7 s; a 97-char URL 12.5 s. The deadline must stay at least twice that.
    @Test func finishDeadlineCoversLongTokens() {
        #expect(State.finishDeadline(for: "") == 5)
        #expect(State.finishDeadline(for: "a3f9c2e1b7d04f6a8e2c9b1d7f3a5e0c4b8d2f6a") >= 2 * 10.7)
        #expect(State.finishDeadline(for: String(repeating: "x", count: 97)) >= 2 * 12.5)
        #expect(State.finishDeadline(for: "12345678901234567890") >= 2 * 6.2)
    }

    @Test func fallbackLineSaysVoiceNotFound() {
        let plan = VoiceResolver.plan(for: "Nobody", voices: [])
        #expect(startupLine(plan, .av) == "Sonari ready, modern engine. Voice Nobody not found, using the system voice.")
    }
}
