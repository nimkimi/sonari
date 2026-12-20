import Foundation
import Testing
@testable import SonariCore

/// Findings from the M4 trust review, each pinned before its fix.
@Suite struct M4ReviewTests {
    /// A self-test whose engine "spoke" without audio is a failed utterance,
    /// both when it steps down and when it settles at the floor.
    @Test func aSilentSelfTestIsNotASuccess() {
        var h = Harness()
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))  // av, then say
        h.send(.speech(.started, utterance: 1))
        h.send(.speech(.finished(words: 0), utterance: 1))
        #expect(h.state.lastUtterance == false)
        // The retest on the floor tier is silent too: it settles, still failed.
        h.send(.speech(.started, utterance: 2))
        h.send(.speech(.finished(words: 0), utterance: 2))
        #expect(h.state.inFlight == nil && h.state.lastUtterance == false)
    }

    /// A self-test that never started is a failed utterance.
    @Test func aSelfTestThatNeverStartsIsNotASuccess() {
        var h = Harness()
        h.boot()  // a heard self-test: true
        #expect(h.state.lastUtterance == true)
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        let id = h.state.inFlight!.id
        h.send(.timer(.startDeadline(utterance: id)))
        #expect(h.state.lastUtterance == false)
    }

    /// A self-test heard in full is still a success.
    @Test func aHeardSelfTestIsASuccess() {
        var h = Harness()
        h.boot()
        #expect(h.state.lastUtterance == true)
    }

    /// Each dead-man line throttles itself only: a token line never mutes "down".
    @Test func eachPingLineHasItsOwnStamp() {
        let p = Paths(home: "/tmp/h")
        let down = p.deadmanStamp("Sonari is down")
        let missing = p.deadmanStamp("Sonari token missing")
        let stale = p.deadmanStamp("Sonari token is stale. Restart Claude.")
        #expect(down == p.deadmanStamp && down == "/tmp/h/.sonari/deadman.stamp")
        #expect(Set([down, missing, stale]).count == 3)
        #expect([missing, stale].allSatisfy { $0.hasPrefix("/tmp/h/.sonari/deadman.") && $0.hasSuffix(".stamp") })
    }
}
