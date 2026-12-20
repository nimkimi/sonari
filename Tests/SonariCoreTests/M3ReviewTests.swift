import Foundation
import Testing
@testable import SonariCore

/// Fixes from the M3 review, each pinned by the behaviour it restores.
@Suite struct M3ReviewTests {
    /// `where` names the `sonari say` session only while it has something to say.
    @Test func whereSkipsAnIdleSaySession() {
        var h = Harness.booted()
        h.send(.agent(.direct("Hello.")))
        h.drain()
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        #expect(h.press(.where) == "Session 1, web: idle.")
        h.drain()
        h.send(.agent(.direct("One. Two.")))
        #expect(h.press(.where) == "say: speaking, 1 queued. Session 1, web: idle.")
    }

    /// A refused hotkey is a system notice: spoken, and no session is made for it.
    @Test func noticeInputSpeaksWithoutASession() {
        var h = Harness.booted()
        h.send(.notice("Shortcut control command S is taken."))
        #expect(h.state.inFlight?.role == .notice)
        h.drain()
        #expect(h.heard == ["Shortcut control command S is taken."])
        #expect(h.state.sessions.isEmpty)
    }

    /// After 20 quiet minutes the first sentence wakes the output before it is spoken.
    @Test func coldKeepAliveComesBeforeSpeech() {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.drain()
        h.at += State.keepAliveFor + 1
        h.send(.timer(.keepAlive))
        #expect(!h.state.keepAlive)
        let fx = h.claude(Hook.display("A", "Back again.\n", final: true))
        let on = fx.firstIndex(of: .keepAlive(true))
        let speak = fx.firstIndex { if case .speak = $0 { true } else { false } }
        #expect(on != nil && speak != nil && on! < speak!)
    }

    /// The PermissionRequest for the dialog a Notification announced replaces it
    /// quietly: no "answered" receipt for a dialog still on screen.
    @Test func aDecisionReplacesANoticeQuietly() {
        var h = Harness.booted()
        h.claude(Hook.notification("A"))
        h.drain()
        #expect(h.heard == ["Session 1, web needs you at the terminal."])
        h.claude(Hook.permission("A"))
        h.drain()
        #expect(h.heard.dropFirst() == ["Permission, session 1, web: Bash, rm -rf build. Answer at the terminal."])
        #expect(h.asks("A").count == 1)

        var u = Harness.booted()
        u.state.mode = .alerts  // the notice is pending, not announced
        u.claude(Hook.notification("A"))
        u.state.mode = .full
        u.claude(Hook.question("A", agent: "sub"))
        u.drain()
        #expect(u.heard.isEmpty && u.asks("A") == ["q1"], "a subagent's decision replaces it too")
    }

    /// Esc and SessionEnd withdraw an announced ask quietly; a submit or Stop
    /// fallback keeps its receipt.
    @Test func fallbackReceipts() {
        for (end, extra, receipt) in [("Interrupt", ["source": "user"], false), ("Interrupt", ["source": "system"], false),
                                      ("SessionEnd", [:], false), ("UserPromptSubmit", [:], true), ("Stop", [:], true)] {
            for ask in [Hook.permission("A"), Hook.notification("A")] {
                var h = Harness.booted()
                h.claude(ask)
                h.drain()
                #expect(h.heard.count == 1)
                h.claude(Hook.event(end, "A", cwd: "/p/web", extra))
                h.drain()
                #expect(h.asks("A").isEmpty)
                #expect(h.heard.contains("Session 1 answered.") == receipt, "\(end) \(extra)")
            }
        }
    }

    static let question = "Question, session 1, web: Which paragraph? Option one: Paragraph 1. Option two: Paragraph 2. Choose by number."

    /// A harness whose startup line still plays, so a reply waits behind it.
    static func selfTesting(_ mode: Mode) -> Harness {
        var h = Harness()
        h.state.mode = mode
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        return h
    }

    /// A `decision` line replaced by a newer reply before it played leaves the
    /// ask unannounced: no receipt for a question never heard, and it is offered again.
    @Test func replacedDecisionLineLeavesTheAskUnannounced() {
        var a = Self.selfTesting(.alerts)
        a.claude(Hook.question("A", cwd: "/p/web"))
        a.press(.decision)
        a.press(.where)
        a.drain()
        #expect(!a.heard.contains(Self.question))
        #expect(a.state.sessions["A"]!.asks.map { $0.phase == .announced } == [false])
        #expect(a.press(.decision) == Self.question, "offered again")

        var f = Self.selfTesting(.full)
        f.claude(Hook.question("A", cwd: "/p/web"))
        f.press(.decision)
        f.press(.where)
        f.drain()
        #expect(f.heard.filter { $0 == Self.question }.count == 1, "its queued announcement still plays")
    }

    /// An ask that ends while its `decision` line waits is not announced after it ended.
    @Test func decisionLineOfAnEndedAskIsNotSpoken() {
        var h = Self.selfTesting(.alerts)
        h.claude(Hook.question("A", cwd: "/p/web"))
        h.press(.decision)
        h.claude(Hook.answered("A", answer: "Paragraph 1"))
        h.drain()
        #expect(!h.heard.contains(Self.question) && !h.heard.contains { $0.hasPrefix("Session 1 answered") })
    }

    /// A failed ask announcement is unannounced and tried again on the next tier;
    /// at the floor it waits for ⌃⌘D instead of failing in a loop.
    @Test func failedAskAnnouncementIsTriedAgain() {
        var h = Harness.booted()
        h.claude(Hook.question("A", cwd: "/p/web"))
        #expect(h.state.inFlight?.text == Self.question)
        h.send(.speech(.failed, utterance: h.state.inFlight!.id))
        let p = h.state.sessions["A"]!.asks[0]
        #expect(p.phase == .queued)
        h.drain()
        #expect(h.heard == ["Speech failed.", Self.question])
        h.claude(Hook.answered("A", answer: "Paragraph 1"))
        h.drain()
        #expect(h.heard.last == "Session 1 answered: Paragraph 1.")

        var floor = Harness.booted()
        floor.state.tier = .say
        floor.claude(Hook.question("A", cwd: "/p/web"))
        floor.send(.speech(.failed, utterance: floor.state.inFlight!.id))
        floor.drain()
        let q = floor.state.sessions["A"]!.asks[0]
        #expect(q.phase == .idle && floor.heard == ["Speech failed."])
        #expect(floor.press(.decision) == Self.question)
    }

    /// Text hush dropped is counted aloud when hush ends, before what follows.
    @Test func hushDropCountIsSpokenWhenHushEnds() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1. a2. a3.\n", final: true, cwd: "/p/web"))
        h.finishCurrent()  // "Session 1, web."
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.press(.hush)
        h.claude(Hook.display("A", "a4. a5.\n", message: "m2", final: true, cwd: "/p/web"))
        h.heard.removeAll()
        h.press(.jump)
        #expect(h.state.lastReply == "5 dropped. Session 2, api.")
        h.drain()
        #expect(h.heard == ["5 dropped.", "Session 2, api.", "b1."], "\(h.heard)")
        h.press(.hush)
        #expect(h.press(.decision) == "No decision waiting.", "counted once")
        // The hushed turn's tail, after hush ended, does not swell the next hush's count.
        h.claude(Hook.display("A", "a6. a7.\n", message: "m3", final: true, cwd: "/p/web"))
        h.press(.hush)
        #expect(h.press(.jump) == "Nothing waiting.")

        var g = Harness.booted()
        g.claude(Hook.display("A", "a1. a2.\n", final: true, cwd: "/p/web"))
        g.finishCurrent()
        g.press(.hush)
        g.drain()
        g.heard.removeAll()
        g.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        g.drain()
        #expect(g.heard == ["2 dropped."])
    }

    /// Unmute says how much the 2,000 cap dropped.
    @Test func unmuteCountsWhatTheCapDropped() {
        var h = Harness.booted()
        h.press(.stop)
        h.drain()
        h.claude(Hook.display("A", String(repeating: "x. ", count: State.muteCap + 3) + "\n", final: true))
        #expect(h.press(.stop) == "Unmuted, 2000 unread in 1 session, 3 dropped.")
        h.press(.stop)
        #expect(h.press(.stop) == "Unmuted, 2000 unread in 1 session.", "counted once")
    }
}
