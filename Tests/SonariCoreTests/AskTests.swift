import Foundation
import Testing
@testable import SonariCore

extension Hook {
    static func question(_ session: String, id: String = "q1", _ text: String = "Which paragraph?",
                         options: [String] = ["Paragraph 1", "Paragraph 2"], cwd: String = "/p/web", agent: String? = nil) -> [UInt8] {
        var f: [String: Any] = ["tool_name": "AskUserQuestion", "tool_use_id": id,
                                "tool_input": ["questions": [["question": text, "options": options.map { ["label": $0] }]]]]
        f["agent_id"] = agent
        return event("PreToolUse", session, cwd: cwd, f)
    }

    static func answered(_ session: String, id: String = "q1", _ text: String = "Which paragraph?", answer: String,
                         cwd: String = "/p/web") -> [UInt8] {
        event("PostToolUse", session, cwd: cwd, ["tool_name": "AskUserQuestion", "tool_use_id": id,
            "tool_input": ["questions": [["question": text]]], "tool_response": ["answers": [text: answer]]])
    }

    static func permission(_ session: String, _ command: String = "rm -rf build", cwd: String = "/p/web") -> [UInt8] {
        event("PermissionRequest", session, cwd: cwd, ["tool_name": "Bash", "tool_input": ["command": command]])
    }

    static func tool(_ name: String, _ session: String, _ command: String = "rm -rf build", id: String = "b1",
                     cwd: String = "/p/web", agent: String? = nil) -> [UInt8] {
        var f: [String: Any] = ["tool_name": "Bash", "tool_use_id": id, "tool_input": ["command": command]]
        f["agent_id"] = agent
        return event(name, session, cwd: cwd, f)
    }

    static func notification(_ session: String, _ type: String = "permission_prompt", message: String? = nil,
                             cwd: String = "/p/web") -> [UInt8] {
        var f: [String: Any] = ["notification_type": type]
        f["message"] = message
        return event("Notification", session, cwd: cwd, f)
    }
}

extension Harness {
    var needsYou: Int { effects.filter { $0 == .earcon(.needsYou) }.count }
    func asks(_ session: String) -> [String] { state.sessions[session]?.asks.map(\.ask.key) ?? [] }
}

@Suite struct AskTests {
    let question = "Question, session 1, web: Which paragraph? Option one: Paragraph 1. Option two: Paragraph 2. Choose by number."

    /// The sound at once, then the announcement after the prose before it.
    @Test func questionSoundsAtOnceAndIsAnnouncedAfterItsProse() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Two options.\nPick", final: true, cwd: "/p/web"))
        let fx = h.claude(Hook.question("A"))
        #expect(fx.contains(.earcon(.needsYou)))
        h.drain()
        #expect(h.heard == ["Session 1, web.", "Two options.", "Pick", question])
        #expect(h.state.sessions["A"]!.asks.first?.phase == .announced)
    }

    /// Several questions: each question, then its options.
    @Test func severalQuestions() {
        var h = Harness.booted()
        h.claude(Hook.event("PreToolUse", "A", cwd: "/p/web", ["tool_name": "AskUserQuestion", "tool_use_id": "q",
            "tool_input": ["questions": [["question": "Framework", "options": [["label": "Vue"], ["label": "`React`"]]],
                                         ["question": "Tests?", "options": [["label": "Yes!"]]]]]]))
        h.drain()
        #expect(h.heard == ["Question, session 1, web: Framework. Option one: Vue. Option two: React. "
                            + "Tests? Option one: Yes! Choose by number."])
    }

    @Test func wordingPerType() {
        var h = Harness.booted()
        h.claude(fixture("pre-tool-use-plan"))
        h.claude(fixture("permission-request"))
        h.claude(fixture("elicitation"))
        h.drain()
        #expect(h.heard == ["Plan, session 1, web. Review it at the terminal.",
                            "Permission, session 1, web: Bash, Remove node_modules directory. Answer at the terminal.",
                            "Input, session 1, web: Which repository should I use? Answer at the terminal."])
        var n = Harness.booted()
        n.claude(fixture("notification-permission"))
        n.drain()
        #expect(n.heard == ["Session 1, web needs you at the terminal."])
    }

    /// The final batch after PreToolUse is still read before the question.
    @Test func finalBatchAfterTheQuestionIsReadFirst() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "First part. ", index: 0, cwd: "/p/web"))
        h.claude(Hook.display("A", "Second", index: 1, cwd: "/p/web"))
        h.claude(Hook.question("A"))
        #expect(h.state.sessions["A"]!.asks.first?.phase == .held)
        h.claude(Hook.display("A", " part. Choose.", index: 2, final: true, cwd: "/p/web"))
        h.drain()
        #expect(h.heard == ["Session 1, web.", "First part.", "Second", "part.", "Choose.", question])
    }

    /// With no final batch the hold ends after 300 ms.
    @Test func holdEndsAfterItsTimer() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Partial", cwd: "/p/web"))
        let fx = h.claude(Hook.question("A"))
        #expect(fx.contains(.after(seconds: 0.3, .askHold(session: "A", key: "q1"))))
        #expect(!h.state.sessions["A"]!.pending.contains { $0.ask != nil })
        h.drain()
        #expect(h.heard == ["Session 1, web.", "Partial", question])
    }

    /// The same key, or a PermissionRequest for the open question's tool: one sound, one sentence.
    @Test func duplicatesFold() {
        var h = Harness.booted()
        h.claude(Hook.question("A"))
        h.claude(Hook.question("A"))
        h.claude(Hook.event("PermissionRequest", "A", cwd: "/p/web", ["tool_name": "AskUserQuestion", "tool_input": ["x": 1]]))
        h.claude(Hook.permission("A"))
        h.claude(Hook.permission("A"))
        h.drain()
        #expect(h.needsYou == 2)
        #expect(h.asks("A") == ["q1", Ask.permissionKey("Bash", #"{"command":"rm -rf build"}"#)])
        #expect(h.heard.count == 2)
    }

    /// An announced question gets a receipt with the answer.
    @Test func receiptForAnAnnouncedQuestion() {
        var h = Harness.booted()
        h.claude(fixture("pre-tool-use-question"))
        h.drain()
        h.claude(fixture("post-tool-use-question"))
        h.drain()
        #expect(h.heard.last == "Session 1 answered: Paragraph 1.")
        #expect(h.state.sessions.values.allSatisfy { $0.asks.isEmpty })
    }

    /// An unannounced ask is withdrawn quietly, its queued announcement removed.
    @Test func unannouncedAskIsWithdrawnQuietly() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "One. Two. Three.\n", final: true, cwd: "/p/web"))
        h.claude(Hook.question("A"))
        h.claude(Hook.answered("A", answer: "Paragraph 2"))
        h.drain()
        #expect(h.heard == ["Session 1, web.", "One.", "Two.", "Three."])
        #expect(h.asks("A").isEmpty)
    }

    @Test func receiptsPerOutcome() {
        func receipt(_ ask: [UInt8], _ end: [UInt8]) -> String? {
            var h = Harness.booted()
            h.claude(ask)
            h.drain()
            h.claude(end)
            h.drain()
            return h.heard.count == 2 ? h.heard.last : nil
        }
        #expect(receipt(Hook.permission("A"), Hook.tool("PostToolUse", "A")) == "Session 1 allowed.")
        #expect(receipt(Hook.permission("A"), Hook.tool("PostToolUseFailure", "A")) == "Session 1 allowed.")
        #expect(receipt(Hook.permission("A"), Hook.tool("PermissionDenied", "A")) == "Session 1 denied by auto mode.")
        #expect(receipt(fixture("pre-tool-use-plan"), Hook.event("PostToolUse", "7f3c9a2e-1b4d-4e8f-9a6c-2d5e8f1b3c7a",
            ["tool_name": "ExitPlanMode", "tool_use_id": "toolu_01P"])) == "Session 1 plan approved.")
        #expect(receipt(fixture("elicitation"), fixture("elicitation-result")) == "Session 1 answered.")
        #expect(receipt(Hook.question("A"), Hook.answered("A", answer: "")) == "Session 1 answered.")
        // Never "any PostToolUse": another call's result leaves the permission open.
        #expect(receipt(Hook.permission("A"), Hook.tool("PostToolUse", "A", "ls")) == nil)
        // A question is matched by its exact tool_use_id only.
        #expect(receipt(Hook.question("A"), Hook.answered("A", id: "q2", answer: "x")) == nil)
    }

    /// Fallbacks: a submit, Esc or SessionEnd resolve every ask; Stop only permissions and notices.
    @Test func fallbacks() {
        var h = Harness.booted()
        h.claude(Hook.question("A"))
        h.claude(Hook.permission("A"))
        h.claude(Hook.event("Stop", "A", cwd: "/p/web"))
        #expect(h.asks("A") == ["q1"])
        h.claude(Hook.event("UserPromptSubmit", "A", cwd: "/p/web"))
        #expect(h.asks("A").isEmpty)
        for end in ["Interrupt", "SessionEnd"] {
            var g = Harness.booted()
            g.claude(Hook.question("A"))
            g.claude(Hook.event(end, "A", ["source": "user"]))
            #expect(g.asks("A").isEmpty)
        }
    }

    /// A notice ask only when none is pending; any later main-agent event but a Notification ends it.
    @Test func noticeAsk() {
        var h = Harness.booted()
        h.claude(Hook.permission("A"))
        h.claude(Hook.notification("A"))
        #expect(h.asks("A").count == 1 && h.needsYou == 1)
        var n = Harness.booted()
        n.claude(Hook.notification("A"))
        n.claude(Hook.notification("A", "elicitation_dialog"))
        n.claude(Hook.notification("A", "quota_auto_resume_stale", message: "x"))
        n.claude(Hook.display("A", "b", agent: "sub", cwd: "/p/web"))
        #expect(n.asks("A") == ["notice"] && n.needsYou == 1)
        n.drain()
        n.claude(Hook.tool("PostToolUse", "A", "curl example.com"))
        #expect(n.asks("A").isEmpty)
        n.drain()
        #expect(n.heard.last == "Session 1 answered.")
    }

    /// quota_auto_resume_stale: a spoken notice, no ask.
    @Test func quotaNotice() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "Hi.\n", final: true, cwd: "/p/web"))
        h.claude(Hook.notification("A", "quota_auto_resume_stale", message: "Auto-resume is stale"))
        h.drain()
        #expect(h.heard.contains("Session 1, web: Auto-resume is stale."))
        #expect(h.asks("A").isEmpty)
    }

    /// Alerts: sound only; ⌃⌘D reads.
    @Test func alertsSoundOnly() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.question("A"))
        h.drain()
        #expect(h.needsYou == 1 && h.heard.isEmpty && h.asks("A") == ["q1"])
    }

    /// A subagent's decision is kept, even as the session's first event.
    @Test func subagentDecisionIsKept() {
        var h = Harness.booted()
        h.claude(Hook.question("A", agent: "sub"))
        #expect(h.needsYou == 1 && h.asks("A") == ["q1"])
    }

    /// A session with a pending ask never expires.
    @Test func pendingAskBlocksExpiry() {
        var h = Harness.booted()
        h.state.mode = .alerts
        h.claude(Hook.question("A"))
        h.at += State.expiry + 10
        h.fire { $0 == .expire(session: "A") }
        #expect(h.state.sessions["A"] != nil)
        #expect(h.timers.contains(.expire(session: "A")))
    }

    /// The speaker prefers a session with an unannounced ask over older text.
    @Test func keepGoingPrefersAnAsk() {
        var h = Harness.booted()
        h.claude(Hook.display("A", "a1.\n", final: true, cwd: "/p/web"))
        h.finishCurrent()  // "Session 1, web."
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.claude(Hook.question("C", cwd: "/p/cli"))
        h.drain()
        #expect(h.heard == ["Session 1, web.", "a1.",
                            "Question, session 3, cli: Which paragraph? Option one: Paragraph 1. Option two: Paragraph 2. Choose by number.",
                            "Session 2, api.", "b1."])
    }
}
