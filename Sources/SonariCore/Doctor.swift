import Foundation

/// What `sonari doctor` measured; the shell gathers it, the core judges it.
public struct DoctorFacts: Sendable {
    /// The app's status reply; nil when it could not be reached.
    public var status: StatusReport?
    /// The settings.json read (never written); nil when there is none.
    public var settings: Data?
    /// `launchctl print` found Sonari 0.x's agents (false when sandboxed).
    public var oldSonariLoaded: Bool
    public var sandboxed: Bool
    /// The login session's token (`launchctl getenv`) and the token file's; nil
    /// when not asked (the sandbox, or a HOME not the account's).
    public var appToken: (launchd: String?, file: String?)?

    public init(status: StatusReport?, settings: Data?, oldSonariLoaded: Bool, sandboxed: Bool,
                appToken: (launchd: String?, file: String?)? = nil) {
        self.status = status
        self.settings = settings
        self.oldSonariLoaded = oldSonariLoaded
        self.sandboxed = sandboxed
        self.appToken = appToken
    }
}

/// Seven rows and one spoken verdict.
public enum Doctor {
    public enum Status: String, Sendable { case ok, warn, fail, unknown }

    public struct Row: Sendable, Equatable {
        public let name: String
        public let status: Status
        /// A phrase that reads on its own in the verdict.
        public let detail: String
    }

    /// Every turn sends these, so a day without one means hooks do not arrive.
    /// Rarer events (an elicitation, a denied permission) are not judged.
    static let judged = ["UserPromptSubmit", "Stop"]
    static let day = 86_400.0

    public static func rows(_ f: DoctorFacts) -> [Row] {
        let audit = Hooks.audit(f.settings)
        let noApp = "app not reachable"
        func fromApp(_ name: String, _ judge: (StatusReport) -> (Status, String)) -> Row {
            guard let s = f.status else { return Row(name: name, status: .unknown, detail: noApp) }
            let (status, detail) = judge(s)
            return Row(name: name, status: status, detail: detail)
        }
        return [
            f.status.map { s in
                s.version == Identity.version ? Row(name: "App", status: .ok, detail: "version \(s.version)")
                    : Row(name: "App", status: .warn, detail: "app runs \(s.version), not \(Identity.version)")
            } ?? Row(name: "App", status: .fail, detail: noApp),
            hooksRow(audit),
            fromApp("Last hooks") { s in
                var broken: Set<String> = []
                if case let .checked(problems) = audit { broken = Set(problems.filter { $0.kind != .ping }.map(\.event)) }
                let (now, last) = (s.now ?? 0, s.lastHook ?? [:])
                // An app up for less than a day with none yet is not evidence.
                let quiet = judged.filter { !broken.contains($0) && now - (last[$0] ?? s.startedAt ?? -.infinity) >= day }
                if !quiet.isEmpty { return (.warn, "no \(quiet.joined(separator: " or ")) hook in 24 hours") }
                return (.ok, s.hookAges.isEmpty ? "none yet" : s.hookAges.joined(separator: ", "))
            },
            fromApp("Last utterance") { s in
                switch s.lastUtterance {
                case nil: (.ok, "nothing spoken yet")
                case true?: (.ok, "finished")
                case false?: (.fail, "last utterance failed")
                }
            },
            fromApp("Chords") { s in
                let refused = s.unregistered ?? []
                return refused.isEmpty ? (.ok, "all registered") : (.warn, "chords not registered: \(list(refused))")
            },
            f.sandboxed ? Row(name: "Sonari 0.x", status: .unknown, detail: "not checked in the sandbox")
                : f.oldSonariLoaded ? Row(name: "Sonari 0.x", status: .warn, detail: "Sonari 0.x still loaded")
                : Row(name: "Sonari 0.x", status: .ok, detail: "not loaded"),
            f.appToken.map { t in
                t.file != nil && t.launchd == t.file ? Row(name: "App token", status: .ok, detail: "apps get the token")
                    : Row(name: "App token", status: .warn, detail: "apps lack the token, restart Sonari, then the Claude app")
            } ?? Row(name: "App token", status: .unknown, detail: "not checked"),
        ]
    }

    static func hooksRow(_ audit: Hooks.Audit) -> Row {
        func row(_ status: Status, _ detail: String) -> Row { Row(name: "Hooks", status: status, detail: detail) }
        let problems: [Hooks.Problem]
        switch audit {
        case .noFile: return row(.fail, "no settings file")
        case .notJSON: return row(.fail, "settings file is not valid JSON")
        case let .checked(p): problems = p
        }
        if problems.isEmpty { return row(.ok, "all \(Hooks.events.count) events") }
        if problems.count { $0.kind == .missing } == Hooks.httpEvents.count { return row(.fail, "no Sonari hooks in settings") }
        if problems.allSatisfy({ $0.kind == .matcherUnverified }) {
            return row(.warn, "\(Hooks.Problem.Kind.matcherUnverified.phrase) \(list(problems.map(\.event), noun: "events"))")
        }
        let parts = Hooks.Problem.Kind.allCases.compactMap { kind in
            let events = problems.filter { $0.kind == kind }.map(\.event)
            return events.isEmpty ? nil : "\(kind.phrase) \(list(events, noun: "events"))"
        }
        return row(.fail, parts.joined(separator: "; "))
    }

    /// "Sonari is healthy.", or every row that is not ok, in order. Inside
    /// the sandbox only the advice to rerun outside it.
    public static func verdict(_ f: DoctorFacts) -> String {
        if f.sandboxed { return "Sonari doctor ran in the sandbox and can't see everything; rerun it outside." }
        let bad = rows(f).filter { $0.status == .warn || $0.status == .fail }
        return bad.isEmpty ? "Sonari is healthy." : "Sonari needs attention: " + bad.map(\.detail).joined(separator: "; ") + "."
    }

    /// One line per row, for the terminal.
    public static func text(_ f: DoctorFacts) -> String {
        let labels: [Status: String] = [.ok: "ok", .warn: "warn", .fail: "FAIL", .unknown: "?"]
        return rows(f).map { r in
            let label = labels[r.status]!
            return label + String(repeating: " ", count: 6 - label.count) + "\(r.name): \(r.detail)"
        }.joined(separator: "\n")
    }

    /// "A", "A and B", "A, B and C"; past three, "N <noun>" when one is given.
    static func list(_ names: [String], noun: String? = nil) -> String {
        if let noun, names.count > 3 { return "\(names.count) \(noun)" }
        guard names.count > 1 else { return names.first ?? "" }
        return names.dropLast().joined(separator: ", ") + " and " + names.last!
    }
}
