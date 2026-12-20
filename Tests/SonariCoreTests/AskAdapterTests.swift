import Foundation
import Testing
@testable import SonariCore

/// Adapter: every decision and resolution hook event.
@Suite struct AskAdapterTests {
    func kinds(_ name: String) -> [Event.Kind] { ClaudeAdapter.events(fixture(name)).events.map(\.kind) }
    let bash = #"{"command":"rm -rf node_modules","description":"Remove node_modules directory"}"#

    @Test func questionKeyedByToolUseID() {
        let input = ClaudeAdapter.canonical(["questions": [["question": "Which paragraph?", "header": "Paragraph",
            "options": [["label": "Paragraph 1", "description": "The opening"], ["label": "Paragraph 2", "description": "The ending"]],
            "multiSelect": false]]])
        #expect(kinds("pre-tool-use-question") == [.decision(Ask(
            key: "toolu_01Q", type: .question, prompt: "",
            questions: [.init(text: "Which paragraph?", options: ["Paragraph 1", "Paragraph 2"])],
            tool: "AskUserQuestion", input: input))])
    }

    @Test func plan() {
        guard case let .decision(ask) = kinds("pre-tool-use-plan").first else { Issue.record("no decision"); return }
        #expect(ask.key == "toolu_01P" && ask.type == .plan && ask.tool == "ExitPlanMode")
    }

    @Test func otherToolsBeforeUseMapToNothing() {
        #expect(ClaudeAdapter.events(Hook.event("PreToolUse", "s", ["tool_name": "Bash", "tool_use_id": "t",
                                                                    "tool_input": ["command": "ls"]])).events.isEmpty)
    }

    @Test func permissionKeyedByToolAndInput() {
        #expect(kinds("permission-request") == [.decision(Ask(
            key: Ask.permissionKey("Bash", bash), type: .permission, prompt: "Bash, Remove node_modules directory",
            questions: [], tool: "Bash", input: bash))])
    }

    /// The description, else the command's first line, else the tool alone.
    @Test func permissionPrompt() {
        func prompt(_ input: Any) -> String? {
            guard case let .decision(a) = ClaudeAdapter.events(Hook.event("PermissionRequest", "s",
                ["tool_name": "Bash", "tool_input": input])).events.first?.kind else { return nil }
            return a.prompt
        }
        #expect(prompt(["command": "npm test\nnpm run lint"]) == "Bash, npm test")
        #expect(prompt(["command": "  "]) == "Bash")
        #expect(prompt(["file_path": "/a"]) == "Bash")
        #expect(prompt("not an object") == "Bash")
    }

    @Test func elicitation() {
        #expect(kinds("elicitation") == [.decision(Ask(
            key: "elic:github:el_1", type: .elicitation, prompt: "Which repository should I use?",
            questions: [], tool: "github", input: nil))])
        guard case let .decision(a) = ClaudeAdapter.events(Hook.event("Elicitation", "s",
            ["mcp_server_name": "db", "message": "Pick one"])).events.first?.kind else { Issue.record("none"); return }
        #expect(a.key == "elic:db:Pick one")
    }

    @Test func notifications() {
        #expect(kinds("notification-permission") == [.decision(Ask(
            key: "notice", type: .notice, prompt: "", questions: [], tool: nil, input: nil))])
        for t in ["elicitation_dialog", "elicitation_url_dialog"] {
            #expect(ClaudeAdapter.events(Hook.notification("s", t)).events.map(\.kind)
                == [.decision(Ask(key: "notice", type: .notice, prompt: "", questions: [], tool: nil, input: nil))])
        }
        #expect(ClaudeAdapter.events(Hook.notification("s", "quota_auto_resume_stale", message: "Auto-resume is stale")).events.map(\.kind)
            == [.status(.notice("Auto-resume is stale"))])
        #expect(ClaudeAdapter.events(Hook.notification("s", "idle_prompt")).events.isEmpty)
    }

    @Test func resolutions() {
        #expect(kinds("post-tool-use-question") == [.resolved(Resolution(
            toolUseID: "toolu_01Q", tool: "AskUserQuestion", input: ClaudeAdapter.canonical(["questions": [["question": "Which paragraph?",
                "header": "Paragraph", "options": [["label": "Paragraph 1", "description": "The opening"],
                ["label": "Paragraph 2", "description": "The ending"]], "multiSelect": false]]]),
            outcome: .answered, answer: "Paragraph 1"))])
        #expect(kinds("post-tool-use") == [.resolved(Resolution(toolUseID: "toolu_01B", tool: "Bash", input: bash, outcome: .allowed))])
        #expect(kinds("post-tool-use-failure") == [.resolved(Resolution(toolUseID: "toolu_01B", tool: "Bash", input: bash, outcome: .failed))])
        #expect(kinds("permission-denied") == [.resolved(Resolution(toolUseID: "toolu_01B", tool: "Bash", input: bash, outcome: .denied))])
        #expect(kinds("elicitation-result") == [.resolved(Resolution(server: "github", outcome: .answered))])
    }

    /// Several questions: answers in question order; answers in `tool_input` also count.
    @Test func answersInQuestionOrder() {
        let input: [String: Any] = ["questions": [["question": "A?"], ["question": "B?"]], "answers": ["B?": "two", "A?": "one"]]
        guard case let .resolved(r) = ClaudeAdapter.events(Hook.event("PostToolUse", "s",
            ["tool_name": "AskUserQuestion", "tool_use_id": "q", "tool_input": input])).events.first?.kind else {
            Issue.record("none"); return
        }
        #expect(r.answer == "one, two")
    }

    @Test func toolEventWithoutToolMapsToNothing() {
        #expect(ClaudeAdapter.events(Hook.event("PostToolUse", "s")).events.isEmpty)
        #expect(ClaudeAdapter.events(Hook.event("PreToolUse", "s", ["tool_name": "AskUserQuestion"])).events.isEmpty)
    }

    /// Scalar `tool_input` must not crash the canonical encoder.
    @Test func canonicalIsSortedAndSafe() {
        #expect(ClaudeAdapter.canonical(["b": 1, "a": [2, 3]]) == #"{"a":[2,3],"b":1}"#)
        #expect(ClaudeAdapter.canonical("x") == nil && ClaudeAdapter.canonical(1) == nil && ClaudeAdapter.canonical(nil) == nil)
        #expect(ClaudeAdapter.canonical(NSNull()) == nil)
    }

    @Test func subagentStopIsNeverRead() {
        #expect(ClaudeAdapter.events(Hook.event("SubagentStop", "s", ["agent_id": "a", "agent_type": "",
                                                                     "last_assistant_message": "write another one"])).events.isEmpty)
    }
    // MARK: Payloads (the reply leaves fast, whatever the tool returned)

    /// The key holds the input's FNV-1a hash, not the input.
    @Test func permissionKeyHashesInput() {
        #expect(Ask.permissionKey("Bash", "") == "perm:Bash:cbf29ce484222325")
        #expect(Ask.permissionKey("Bash", "a") == "perm:Bash:af63dc4c8601ec8c")
        #expect(Ask.permissionKey("Bash", nil) == "perm:Bash:")
        #expect(Ask.permissionKey("Edit", "a") == "perm:Edit:af63dc4c8601ec8c")
    }

    /// Only top-level members count: look-alike keys, escaped quotes, a trailing
    /// backslash and brackets inside payload strings never leak out.
    @Test func onlyTopLevelMembersAreRead() {
        let body = #"""
         { "tool_response" : {"session_id": "inner", "x": ["a\"}", "b\\", {"hook_event_name": "Stop"}], "y": "]}\\\""},
          "hook_event_name":"PostToolUse", "session_id" : "outer", "tool_input": {"command": "ls \"}\""},
          "tool_name": "Bash", "tool_use_id": "t", "n": -1.5e3, "ok": true, "none": null }
        """#
        let (name, events) = ClaudeAdapter.events(Array(body.utf8))
        #expect(name == "PostToolUse")
        #expect(events == [Event(session: "outer", label: "session", kind: .resolved(Resolution(
            toolUseID: "t", tool: "Bash", input: #"{"command":"ls \"}\""}"#, outcome: .allowed)))])
        #expect(ClaudeAdapter.events(Array(#"{"session_id":"s","hook_event_name":"Stop"}"#.utf8)).events.count == 2)
        #expect(ClaudeAdapter.events(Array("{}".utf8)).name == "invalid")
        // Every JSON whitespace, around keys, scalars and the object.
        #expect(ClaudeAdapter.events(Array("\r\n{\t\"session_id\"\r:\n\"s\",\"n\":1\t,\"m\":2\r,\"hook_event_name\":\"Stop\" }\t".utf8))
            .events.count == 2)
    }

    @Test func malformedBodiesAreInvalid() {
        for body in [#"{"session_id":"s""#, #"{"session_id":"s"} x"#, #"{"session_id":"s,"#, #"{"session_id" "s"}"#,
                     #"{"session_id":"s",}"#, #"{"session_id":"s","tool_input":{"a":1}"#, #"["session_id"]"#, "",
                     #"{"session_id":}"#, #"{"session_id":"s" "x":1}"#, #"{"session_id":"s","tool_input":"\"}"#,
                     #"{"session_id":"s","tool_input":}"#] {
            #expect(ClaudeAdapter.events(Array(body.utf8)).name == "invalid", "\(body)")
        }
    }

    /// A resolution's input is parsed only when an open permission ask could match it.
    @Test func resolutionInputOnlyWhenItMatters() {
        let post = Hook.event("PostToolUse", "s", ["tool_name": "Bash", "tool_use_id": "t", "tool_input": ["command": "ls"]])
        var asked: [String] = []
        let quiet = ClaudeAdapter.events(post) { session, tool in asked.append("\(session) \(tool)"); return false }
        #expect(quiet.events.map(\.kind) == [.resolved(Resolution(toolUseID: "t", tool: "Bash", outcome: .allowed))])
        #expect(asked == ["s Bash"])
        #expect(ClaudeAdapter.events(post) { _, _ in true }.events.map(\.kind)
            == [.resolved(Resolution(toolUseID: "t", tool: "Bash", input: #"{"command":"ls"}"#, outcome: .allowed))])
        // A question's answer needs its input whatever the asks.
        let answer = Hook.event("PostToolUse", "s", ["tool_name": "AskUserQuestion", "tool_use_id": "q",
            "tool_input": ["questions": [["question": "A?"]]], "tool_response": ["answers": ["A?": "one"]]])
        guard case let .resolved(r) = ClaudeAdapter.events(answer, inputMatters: { _, _ in false }).events.first?.kind else {
            Issue.record("none"); return
        }
        #expect(r.answer == "one" && r.input == nil)
    }

    /// handleClaude parses a resolution's input only for a tool with an open permission ask.
    @Test func handleClaudeMatchesOpenPermissions() {
        var h = Harness.booted()
        h.claude(Hook.permission("A"))
        h.claude(Hook.event("PostToolUse", "A", cwd: "/p/web", ["tool_name": "Read", "tool_use_id": "r", "tool_input": ["command": "rm -rf build"]]))
        #expect(h.state.sessions["A"]!.asks.count == 1)
        h.claude(Hook.event("PostToolUse", "A", cwd: "/p/web", ["tool_name": "Bash", "tool_use_id": "b", "tool_input": ["command": "rm -rf build"]]))
        #expect(h.state.sessions["A"]!.asks.isEmpty)
    }
}
