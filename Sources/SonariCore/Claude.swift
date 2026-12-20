import Foundation

/// Neutral events, one per hook payload. The
/// `session` kind is implicit: the first event of an unknown id creates it.
public struct Event: Sendable, Equatable {
    public enum Status: Sendable, Equatable {
        case turnStart
        /// `background`: the turn left background tasks or session crons.
        case turnDone(background: Bool)
        case interrupted(byUser: Bool)
        /// The error kind (StopFailure's `error`), never its message.
        case error(String)
        case ended
        /// A Notification worth a line but no ask (quota_auto_resume_stale).
        case notice(String)
    }

    public enum Kind: Sendable, Equatable {
        /// A MessageDisplay batch.
        case prose(text: String, turn: String?, message: String, index: Int, final: Bool)
        /// Stop's `last_assistant_message` (the Stop rule decides if it is read).
        case final(String)
        /// `sonari say`: one complete message.
        case direct(String)
        case status(Status)
        case decision(Ask)
        case resolved(Resolution)
    }

    public let session: String
    public let label: String
    /// Inside a subagent (`agent_id`): prose is dropped.
    public let subagent: Bool
    public let kind: Kind

    public init(session: String, label: String, subagent: Bool = false, kind: Kind) {
        self.session = session
        self.label = label
        self.subagent = subagent
        self.kind = kind
    }

    /// The direct session's key: empty, which no hook can send.
    public static let directSession = ""

    /// `sonari say`: one complete message from the direct session.
    public static func direct(_ text: String) -> Event {
        Event(session: directSession, label: "say", kind: .direct(text))
    }
}

/// Claude Code hook JSON to neutral events. Unknown events and bodies without
/// a session id map to nothing.
public enum ClaudeAdapter {
    static let known: Set<String> = ["MessageDisplay", "UserPromptSubmit", "Stop", "StopFailure", "Interrupt", "SessionEnd",
                                     "PreToolUse", "PermissionRequest", "PostToolUse", "PostToolUseFailure",
                                     "PermissionDenied", "Elicitation", "ElicitationResult", "Notification"]
    static let noticeTypes: Set<String> = ["permission_prompt", "elicitation_dialog", "elicitation_url_dialog"]

    /// `name` is a known event name, "other" or "invalid", safe to log.
    /// `inputMatters(session, tool)`: whether a tool's resolution can match an
    /// open permission ask; when not, its `tool_input` is never parsed.
    public static func events(_ body: [UInt8], inputMatters: (_ session: String, _ tool: String) -> Bool = { _, _ in true })
        -> (name: String, events: [Event]) {
        guard let body = Body(body), let session = body.o["session_id"] as? String, !session.isEmpty else { return ("invalid", []) }
        let o = body.o
        let raw = o["hook_event_name"] as? String ?? ""
        let name = known.contains(raw) ? raw : "other"
        let folder = ((o["cwd"] as? String) ?? "").split(separator: "/").last.map(String.init) ?? "session"
        let subagent = !((o["agent_id"] as? String) ?? "").isEmpty
        func event(_ kind: Event.Kind) -> Event { Event(session: session, label: folder, subagent: subagent, kind: kind) }
        func nonEmpty(_ key: String) -> Bool {
            guard let v = o[key] else { return false }
            return (v as? [Any])?.isEmpty == false || (v as? [String: Any])?.isEmpty == false
        }
        switch name {
        case "MessageDisplay":
            return (name, [event(.prose(text: o["delta"] as? String ?? "", turn: o["turn_id"] as? String,
                                        message: o["message_id"] as? String ?? "", index: o["index"] as? Int ?? 0,
                                        final: o["final"] as? Bool ?? true))])
        case "UserPromptSubmit":
            return (name, [event(.status(.turnStart))])
        case "Stop":
            return (name, [event(.final(o["last_assistant_message"] as? String ?? "")),
                           event(.status(.turnDone(background: nonEmpty("background_tasks") || nonEmpty("session_crons"))))])
        case "StopFailure":
            // `last_assistant_message` is the API error string here: never read.
            return (name, [event(.status(.error(o["error"] as? String ?? "unknown")))])
        case "Interrupt":
            return (name, [event(.status(.interrupted(byUser: o["source"] as? String == "user")))])
        case "SessionEnd":
            return (name, [event(.status(.ended))])
        case "Notification":
            let type = o["notification_type"] as? String ?? ""
            if noticeTypes.contains(type) { return (name, [event(.decision(Ask(key: "notice", type: .notice)))]) }
            if type == "quota_auto_resume_stale" { return (name, [event(.status(.notice(o["message"] as? String ?? "")))]) }
            return (name, [])
        case "Elicitation":
            let server = o["mcp_server_name"] as? String ?? ""
            let message = o["message"] as? String ?? ""
            return (name, [event(.decision(Ask(key: "elic:\(server):\(o["elicitation_id"] as? String ?? message)",
                                               type: .elicitation, prompt: message, tool: server)))])
        case "ElicitationResult":
            return (name, [event(.resolved(Resolution(server: o["mcp_server_name"] as? String ?? "", outcome: .answered)))])
        default:
            return (name, tool(name, body) { inputMatters(session, $0) }.map { [event($0)] } ?? [])
        }
    }

    /// A hook body: its small fields parsed, its payload fields left as bytes
    /// until asked for (only the object's own structure is checked up front).
    struct Body {
        static let payload = ["tool_input", "tool_response"]
        let o: [String: Any]
        private let bytes: [UInt8]
        private let ranges: [String: Range<Int>]

        init?(_ bytes: [UInt8]) {
            guard let members = bytes.withUnsafeBufferPointer(JSONMembers.scan) else { return nil }
            var small: [UInt8] = Array("{".utf8)
            var ranges: [String: Range<Int>] = [:]
            for m in members {
                if let key = Self.payload.first(where: { bytes[m.key].elementsEqual("\"\($0)\"".utf8) }) {
                    ranges[key] = ranges[key] ?? m.value  // a duplicated key keeps its first, as JSONSerialization does
                    continue
                }
                if small.count > 1 { small += ",".utf8 }
                small += bytes[m.key] + ":".utf8 + bytes[m.value]
            }
            small += "}".utf8
            guard let o = try? JSONSerialization.jsonObject(with: Data(small)) as? [String: Any] else { return nil }
            (self.o, self.bytes, self.ranges) = (o, bytes, ranges)
        }

        /// A payload field, parsed now.
        func payload(_ key: String) -> Any? {
            ranges[key].flatMap { try? JSONSerialization.jsonObject(with: Data(bytes[$0]), options: .fragmentsAllowed) }
        }
    }

    /// The tool events: PreToolUse and PermissionRequest ask, the rest resolve.
    /// `inputMatters(tool)`: a resolution's input is parsed only when it can match.
    static func tool(_ name: String, _ body: Body, inputMatters: (String) -> Bool) -> Event.Kind? {
        let o = body.o
        guard let tool = o["tool_name"] as? String, !tool.isEmpty else { return nil }
        let id = o["tool_use_id"] as? String
        switch name {
        case "PreToolUse":
            guard let id else { return nil }
            switch tool {
            case "AskUserQuestion":
                let raw = body.payload("tool_input")
                return .decision(Ask(key: id, type: .question, questions: questions(raw), tool: tool, input: canonical(raw)))
            case "ExitPlanMode":
                return .decision(Ask(key: id, type: .plan, tool: tool, input: canonical(body.payload("tool_input"))))
            default:
                return nil
            }
        case "PermissionRequest":
            // No tool_use_id: the call is known only by its tool and input.
            let raw = body.payload("tool_input")
            let input = canonical(raw)
            return .decision(Ask(key: Ask.permissionKey(tool, input), type: .permission,
                                 prompt: permissionPrompt(tool, raw), tool: tool, input: input))
        case "PostToolUse", "PostToolUseFailure", "PermissionDenied":
            let question = name == "PostToolUse" && tool == "AskUserQuestion"
            let matters = inputMatters(tool)
            let raw = question || matters ? body.payload("tool_input") : nil
            let input = matters ? canonical(raw) : nil
            switch name {
            case "PostToolUse":
                return .resolved(Resolution(toolUseID: id, tool: tool, input: input, outcome: question ? .answered : .allowed,
                                            answer: question ? answers(raw, body.payload("tool_response")) : nil))
            case "PostToolUseFailure":
                return .resolved(Resolution(toolUseID: id, tool: tool, input: input, outcome: .failed))
            default:
                return .resolved(Resolution(toolUseID: id, tool: tool, input: input, outcome: .denied))
            }
        default:
            return nil
        }
    }

    /// `tool_input` as sorted-key JSON, so equal calls compare equal. Nil
    /// for a scalar: JSONSerialization would raise on it, not throw.
    static func canonical(_ value: Any?) -> String? {
        guard let value, value is [String: Any] || value is [Any], JSONSerialization.isValidJSONObject(value),
              let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys]) else { return nil }
        return String(decoding: data, as: UTF8.self)
    }

    static func questions(_ input: Any?) -> [Ask.Question] {
        let list = (input as? [String: Any])?["questions"] as? [[String: Any]] ?? []
        return list.map { q in
            Ask.Question(text: q["question"] as? String ?? "",
                         options: (q["options"] as? [[String: Any]] ?? []).compactMap { $0["label"] as? String })
        }
    }

    /// "Bash, <description>", else the command's first line, else the tool alone.
    static func permissionPrompt(_ tool: String, _ input: Any?) -> String {
        let o = input as? [String: Any] ?? [:]
        let detail = [o["description"], o["command"]].lazy
            .compactMap { ($0 as? String)?.split(separator: "\n").first?.trimmingCharacters(in: .whitespaces) }
            .first { !$0.isEmpty }
        return detail.map { "\(tool), \($0)" } ?? tool
    }

    /// AskUserQuestion's `answers` (question text to label), in question order.
    static func answers(_ input: Any?, _ response: Any?) -> String? {
        let map = ((response as? [String: Any])?["answers"] ?? (input as? [String: Any])?["answers"]) as? [String: Any] ?? [:]
        let labels = questions(input).compactMap { map[$0.text] as? String }.filter { !$0.isEmpty }
        return labels.isEmpty ? nil : labels.joined(separator: ", ")
    }
}

/// One `/claude` request: routing and the reply live in the core. The
/// reply is always empty (sessionTitle waits for P2b). `child`: the request
/// came from a nested `claude -p` (`X-Sonari-Child: 1`) and is ignored.
public func handleClaude(_ state: State, _ body: [UInt8], child: Bool, at: Double) -> (State, [Effect], reply: [UInt8]) {
    let (name, events) = ClaudeAdapter.events(body) { session, tool in
        state.sessions[session]?.asks.contains { $0.ask.type == .permission && $0.ask.tool == tool } == true
    }
    if child { return (state, [.log("claude \(name) child")], []) }
    var s = state
    if ClaudeAdapter.known.contains(name) { s.lastHook[name] = at }
    var fx: [Effect] = [.log("claude \(name)")]
    for e in events {
        let (next, more) = reduce(s, .agent(e), at: at)
        s = next
        fx += more
    }
    return (s, fx, [])
}
