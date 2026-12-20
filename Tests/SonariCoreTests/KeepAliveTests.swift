import Foundation
import Testing
@testable import SonariCore

/// The Bluetooth keep-alive: on while a Claude session exists and the
/// last sound or event is under 20 minutes old; the core decides, the shell plays.
@Suite struct KeepAliveTests {
    func keepAlives(_ fx: [Effect]) -> [Bool] { fx.compactMap { if case let .keepAlive(on) = $0 { on } else { nil } } }

    @Test func onWithAClaudeSessionOnlyOnce() {
        var h = Harness.booted()
        #expect(keepAlives(h.effects).isEmpty)
        h.send(.say("d", "Hello."))
        #expect(keepAlives(h.effects).isEmpty, "sonari say alone keeps nothing awake")
        let fx = h.claude(Hook.display("A", "a1.\n", final: true))
        #expect(keepAlives(fx) == [true] && h.state.keepAlive)
        #expect(fx.contains(.after(seconds: State.keepAliveFor, .keepAlive)))
        h.claude(Hook.display("A", "a2.\n", index: 1, final: true))
        h.drain()
        #expect(keepAlives(h.effects) == [true])
    }

    /// Twenty minutes with no sound or event: off. Activity before then re-arms the check.
    @Test func offAfterTwentyQuietMinutes() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.drain()
        h.at += 600
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.drain()
        h.at += State.keepAliveFor - 600 + 1
        let early = h.send(.timer(.keepAlive))
        #expect(keepAlives(early).isEmpty && h.state.keepAlive)
        #expect(early.contains { if case let .after(t, .keepAlive) = $0 { t > 500 && t < 700 } else { false } })
        h.at += 700
        #expect(keepAlives(h.send(.timer(.keepAlive))) == [false])
        #expect(!h.state.keepAlive)
    }

    /// A cold needsYou wakes the output first, so the headset does not swallow it.
    @Test func coldNeedsYouWakesTheOutputFirst() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.at += State.keepAliveFor + 1
        h.send(.timer(.keepAlive))
        #expect(!h.state.keepAlive)
        let fx = h.claude(Hook.question("A"))
        let i = fx.firstIndex(of: .keepAlive(true)), j = fx.firstIndex(of: .earcon(.needsYou))
        #expect(i != nil && j != nil && i! < j!)
    }

    @Test func offWhenTheLastClaudeSessionCloses() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        let fx = h.claude(Hook.event("SessionEnd", "A"))
        #expect(keepAlives(fx) == [false])
    }
}
