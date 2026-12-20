import Foundation
import Testing
@testable import SonariCore

@Suite struct LastHookTests {
    /// Known event names only, at the request's time; children and junk leave no mark.
    @Test func recordedPerKnownEvent() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        let submit = h.at
        h.claude(Hook.display("A", "Hi.\n"))
        h.claude(Hook.event("Stop", "A"))
        h.claude(Hook.event("Stop", "B"))
        let stop = h.at
        h.claude(Hook.event("SubagentStop", "A"))
        h.claude(Array("nope".utf8))
        h.claude(Hook.event("SessionEnd", "A"), child: true)
        #expect(h.state.lastHook == ["UserPromptSubmit": submit, "MessageDisplay": submit + 0.1, "Stop": stop])
    }

    @Test func lastUtteranceFinishedOrFailed() {
        var h = Harness()
        #expect(h.state.lastUtterance == nil)
        h.boot()
        #expect(h.state.lastUtterance == true)
        h.send(.say("a", "One."))
        h.send(.speech(.failed, utterance: h.state.inFlight!.id))
        #expect(h.state.lastUtterance == false)
        h.drain()
        #expect(h.state.lastUtterance == true)
    }

    @Test func statusCarriesThemWithItsNow() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A"))
        let r = StatusReport(state: h.state, version: "v", now: h.at + 90, unregistered: ["hush"])
        #expect(r.lastHook == h.state.lastHook && r.now == h.at + 90 && r.lastUtterance == true)
        #expect(r.unregistered == ["hush"])
        #expect(r.text.hasSuffix("\nHooks: UserPromptSubmit 1 min ago, Stop 1 min ago."))
        #expect(StatusReport(state: h.state, version: "v").now == h.state.now)
        let back = try? JSONDecoder().decode(StatusReport.self, from: JSONEncoder().encode(r))
        #expect(back == r)
    }

    @Test func ages() {
        #expect(StatusReport.age(0) == "just now")
        #expect(StatusReport.age(59.9) == "59 s ago")
        #expect(StatusReport.age(60) == "1 min ago")
        #expect(StatusReport.age(3599) == "59 min ago")
        #expect(StatusReport.age(3600) == "1 h ago")
        #expect(StatusReport.age(-5) == "just now")
    }
}
