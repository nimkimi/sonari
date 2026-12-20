import Foundation

/// The hook block, as data and as the text `sonari hooks` prints,
/// and the read-only diff `doctor` runs over a settings.json. The token is
/// never an input: every header reads `$SONARI_TOKEN`.
public enum Hooks {
    public enum Kind: Sendable { case http, ping }

    public static let url = "http://127.0.0.1:\(Identity.port)/claude"
    public static let pingCommand = "$HOME/\(Identity.appDirName)/bin/sonari ping"
    /// The shell-profile line the user adds; the token stays in its 0600 file.
    public static let exportLine = "export SONARI_TOKEN=\"$(cat ~/\(Identity.appDirName)/token)\""
    /// The port-only `sandbox.network.allowedDomains` entry, for users of Claude Code's sandbox.
    public static let allowedDomain = "127.0.0.1:\(Identity.port)"
    static let timeout = 2

    /// Documented order: event, matcher, hooks.
    public static let events: [(name: String, matcher: String?, hooks: [Kind])] = [
        ("MessageDisplay", nil, [.http]),
        ("UserPromptSubmit", nil, [.http]),
        ("PreToolUse", "AskUserQuestion|ExitPlanMode", [.http]),
        ("PermissionRequest", nil, [.http]),
        ("PostToolUse", nil, [.http]),
        ("PostToolUseFailure", nil, [.http]),
        ("PermissionDenied", nil, [.http]),
        ("Elicitation", nil, [.http]),
        ("ElicitationResult", nil, [.http]),
        ("Notification", "permission_prompt|elicitation_dialog|elicitation_url_dialog|quota_auto_resume_stale", [.http]),
        ("Stop", nil, [.http, .ping]),
        ("StopFailure", nil, [.http]),
        ("Interrupt", nil, [.http]),
        ("SessionEnd", nil, [.http]),
        ("SessionStart", nil, [.ping]),
    ]

    public static var httpEvents: Set<String> { Set(events.filter { $0.hooks.contains(.http) }.map(\.name)) }

    static func hook(_ kind: Kind) -> [String: Any] {
        switch kind {
        case .http:
            ["type": "http", "url": url, "timeout": timeout,
             "headers": ["X-Sonari-Token": "$SONARI_TOKEN", "X-Sonari-Child": "$CLAUDE_CODE_CHILD_SESSION"],
             "allowedEnvVars": ["SONARI_TOKEN", "CLAUDE_CODE_CHILD_SESSION"]]
        case .ping:
            ["type": "command", "command": pingCommand, "timeout": timeout]
        }
    }

    /// `{"hooks": {...}}`, ready to merge into settings.json.
    public static var block: [String: Any] {
        var hooks: [String: Any] = [:]
        for e in events {
            var group: [String: Any] = ["hooks": e.hooks.map(hook)]
            group["matcher"] = e.matcher
            hooks[e.name] = [group]
        }
        return ["hooks": hooks]
    }

    public static var json: String {
        // Safe: every value is a JSON type.
        let data = try! JSONSerialization.data(withJSONObject: block,
                                               options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        return String(decoding: data, as: UTF8.self)
    }

    /// The block, then the export line and the sandbox entry.
    public static var text: String {
        json + "\n\n" + exportLine + "\n" + "sandbox.network.allowedDomains: \"\(allowedDomain)\""
    }

    public struct Problem: Sendable, Equatable {
        /// Declaration order is the order doctor reports them in.
        public enum Kind: Sendable, Equatable, CaseIterable {
            /// No Sonari http hook on the event.
            case missing
            /// A Sonari http hook (it sends `X-Sonari-Token`) with another URL.
            case wrongURL
            /// Its token header is not `$SONARI_TOKEN`, or `allowedEnvVars` lacks it.
            case token
            /// Every group holding it has a matcher narrower than the block's,
            /// so the events it needs may never reach it.
            case matcher
            /// Its group's matcher is a regex, not a list of names: not evaluated.
            case matcherUnverified
            /// No dead-man `sonari ping` command.
            case ping

            /// How doctor names it, before the events.
            public var phrase: String {
                switch self {
                case .missing: "hooks missing for"
                case .wrongURL: "wrong hook URL for"
                case .token: "token header not $SONARI_TOKEN for"
                case .matcher: "hook matcher differs from the block for"
                case .matcherUnverified: "can't verify the hook matcher for"
                case .ping: "dead-man hook missing for"
                }
            }
        }

        public let kind: Kind
        public let event: String

        public init(_ kind: Kind, _ event: String) {
            self.kind = kind
            self.event = event
        }
    }

    /// A settings.json as doctor finds it.
    public enum Audit: Sendable, Equatable {
        case noFile, notJSON
        case checked([Problem])
    }

    public static func audit(_ settings: Data?) -> Audit {
        guard let settings else { return .noFile }
        return problems(settings).map(Audit.checked) ?? .notJSON
    }

    /// What a settings.json lacks, in documented order; nil when it is not a JSON
    /// object. Other hooks on the same events are left alone.
    public static func problems(_ settings: Data) -> [Problem]? {
        guard let root = try? JSONSerialization.jsonObject(with: settings) as? [String: Any] else { return nil }
        let all = root["hooks"] as? [String: Any] ?? [:]
        var out: [Problem] = []
        for e in events {
            let groups = all[e.name] as? [[String: Any]] ?? []
            let hooks = groups.flatMap(Self.hooks(in:))
            if e.hooks.contains(.http) {
                let ours = hooks.filter(isOurs)
                func right(_ h: [String: Any]) -> Bool { h["url"] as? String == url && tokenRead(h) }
                if ours.isEmpty {
                    out.append(Problem(.missing, e.name))
                } else if !ours.contains(where: right) {
                    out.append(Problem(ours.contains { $0["url"] as? String == url } ? .token : .wrongURL, e.name))
                } else {
                    let carrying = groups.filter { Self.hooks(in: $0).contains(where: right) }
                    switch coverage(carrying.map { $0["matcher"] as? String }, of: e.matcher) {
                    case .covers: break
                    case .unknown: out.append(Problem(.matcherUnverified, e.name))
                    case .narrows: out.append(Problem(.matcher, e.name))
                    }
                }
            }
            if e.hooks.contains(.ping), !hooks.contains(where: isPing) {
                out.append(Problem(.ping, e.name))
            }
        }
        return out
    }

    static func hooks(in group: [String: Any]) -> [[String: Any]] { group["hooks"] as? [[String: Any]] ?? [] }

    enum Coverage { case covers, unknown, narrows }

    /// Do groups under `matchers` together receive every event the block's
    /// `need` does? No matcher, "" and "*" receive all. A plain alternation of
    /// names is compared as a set (the union across groups); anything else is
    /// a regex and is not evaluated.
    static func coverage(_ matchers: [String?], of need: String?) -> Coverage {
        let ms = matchers.map { ($0 ?? "").trimmingCharacters(in: .whitespaces) }
        if ms.contains(where: { $0.isEmpty || $0 == "*" }) { return .covers }
        let names = ms.compactMap(plainNames)
        if let need, Set(need.split(separator: "|").map(String.init)).isSubset(of: names.reduce([], { $0.union($1) })) {
            return .covers
        }
        return names.count < ms.count ? .unknown : .narrows
    }

    /// "A|B_c" as its names; nil for anything that is not a plain alternation.
    static func plainNames(_ matcher: String) -> Set<String>? {
        let parts = matcher.split(separator: "|", omittingEmptySubsequences: false)
        let plain = parts.allSatisfy { p in !p.isEmpty && p.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "_") } }
        return plain ? Set(parts.map(String.init)) : nil
    }

    /// Sonari's http hook: it calls the endpoint or sends the token header.
    static func isOurs(_ hook: [String: Any]) -> Bool {
        hook["type"] as? String == "http"
            && (hook["url"] as? String == url || (hook["headers"] as? [String: Any])?["X-Sonari-Token"] != nil)
    }

    static func tokenRead(_ hook: [String: Any]) -> Bool {
        (hook["headers"] as? [String: Any])?["X-Sonari-Token"] as? String == "$SONARI_TOKEN"
            && (hook["allowedEnvVars"] as? [String] ?? []).contains("SONARI_TOKEN")
    }

    /// `$HOME/`, `~/` or an absolute home all name the same binary.
    static func isPing(_ hook: [String: Any]) -> Bool {
        guard hook["type"] as? String == "command", let c = hook["command"] as? String else { return false }
        return c.trimmingCharacters(in: .whitespaces).hasSuffix("/\(Identity.appDirName)/bin/sonari ping")
    }
}
