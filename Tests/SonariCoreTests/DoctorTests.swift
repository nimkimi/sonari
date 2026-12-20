import Foundation
import Testing
@testable import SonariCore

@Suite struct DoctorTests {
    /// An app that heard a submit and a Stop a minute ago and spoke since.
    func report(version: String = Identity.version, hooksAgo: Double = 60, unregistered: [String] = []) -> StatusReport {
        var h = Harness.booted()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A"))
        return StatusReport(state: h.state, version: version, now: h.at + hooksAgo, unregistered: unregistered)
    }

    func facts(_ settings: String? = "complete", status: StatusReport?? = nil, old: Bool = false,
               sandboxed: Bool = false, appToken: (launchd: String?, file: String?)? = ("t", "t")) -> DoctorFacts {
        DoctorFacts(status: status ?? report(), settings: settings.map(settingsFixture), oldSonariLoaded: old, sandboxed: sandboxed,
                    appToken: appToken)
    }

    func statuses(_ f: DoctorFacts) -> [Doctor.Status] { Doctor.rows(f).map(\.status) }

    @Test func healthy() {
        let rows = Doctor.rows(facts())
        #expect(rows.map(\.name) == ["App", "Hooks", "Last hooks", "Last utterance", "Chords", "Sonari 0.x", "App token"])
        #expect(rows.allSatisfy { $0.status == .ok })
        #expect(Doctor.verdict(facts()) == "Sonari is healthy.")
    }

    /// The Last hooks row lists each event heard from as status does, in documented order.
    @Test func lastHooksListsTheStatusAges() {
        let r = report()
        #expect(r.hookAges == ["UserPromptSubmit 1 min ago", "Stop 1 min ago"])
        #expect(Doctor.rows(facts(status: r))[2].detail == "UserPromptSubmit 1 min ago, Stop 1 min ago")
    }

    /// The milestone's done-when: Sonari 0.x still loaded is the one expected warning.
    @Test func oldSonariLoadedWarns() {
        let f = facts(old: true)
        #expect(statuses(f) == [.ok, .ok, .ok, .ok, .ok, .warn, .ok])
        #expect(Doctor.verdict(f) == "Sonari needs attention: Sonari 0.x still loaded.")
    }

    @Test func missingEvents() {
        let f = facts("missing-events")
        #expect(statuses(f) == [.ok, .fail, .ok, .ok, .ok, .ok, .ok])
        #expect(Doctor.verdict(f) == "Sonari needs attention: hooks missing for Stop and SessionEnd.")
    }

    @Test func wrongPort() {
        let f = facts("wrong-port")
        #expect(statuses(f)[1] == .fail)
        #expect(Doctor.verdict(f) == "Sonari needs attention: wrong hook URL for 14 events.")
    }

    /// A token written into settings is named as a problem and never repeated.
    @Test func literalToken() {
        let f = facts("literal-token")
        #expect(statuses(f)[1] == .fail)
        #expect(Doctor.verdict(f) == "Sonari needs attention: token header not $SONARI_TOKEN for 14 events.")
        let all = Doctor.text(f) + Doctor.verdict(f)
        #expect(!all.contains("abab"))
    }

    @Test func pingAndMixedProblems() {
        let text = String(decoding: settingsFixture("missing-events"), as: UTF8.self)
            .replacingOccurrences(of: "$HOME/.sonari/bin/sonari ping", with: "true")
            .replacingOccurrences(of: "127.0.0.1:47780/claude", with: "127.0.0.1:1/claude")
        let f = DoctorFacts(status: report(), settings: Data(text.utf8), oldSonariLoaded: false, sandboxed: false)
        #expect(Doctor.verdict(f) == "Sonari needs attention: hooks missing for Stop and SessionEnd; "
            + "wrong hook URL for 12 events; dead-man hook missing for Stop and SessionStart.")
    }

    @Test func noSettings() {
        #expect(Doctor.verdict(facts(nil)) == "Sonari needs attention: no settings file.")
        let none = DoctorFacts(status: report(), settings: Data("{}".utf8), oldSonariLoaded: false, sandboxed: false)
        #expect(Doctor.verdict(none) == "Sonari needs attention: no Sonari hooks in settings.")
        let bad = DoctorFacts(status: report(), settings: Data("{".utf8), oldSonariLoaded: false, sandboxed: false)
        #expect(Doctor.verdict(bad) == "Sonari needs attention: settings file is not valid JSON.")
    }

    /// The app down: the rows it reports are unknown, not failures of their own.
    @Test func appDown() {
        let f = facts(status: .some(nil))
        #expect(statuses(f) == [.fail, .ok, .unknown, .unknown, .unknown, .ok, .ok])
        #expect(Doctor.verdict(f) == "Sonari needs attention: app not reachable.")
    }

    @Test func versionMismatchWarns() {
        let f = facts(status: report(version: "0.3.0-m3"))
        #expect(statuses(f)[0] == .warn)
        #expect(Doctor.verdict(f) == "Sonari needs attention: app runs 0.3.0-m3, not \(Identity.version).")
    }

    /// Only the events every turn sends are judged; none in 24 h warns.
    @Test func lastHooks() {
        #expect(statuses(facts(status: report(hooksAgo: 86_399)))[2] == .ok)
        let f = facts(status: report(hooksAgo: 86_400))
        #expect(statuses(f)[2] == .warn)
        #expect(Doctor.verdict(f) == "Sonari needs attention: no UserPromptSubmit or Stop hook in 24 hours.")
        // Up for a day, only a submit seen: Stop is named alone.
        var h = Harness.booted()
        h.at += 90_000
        h.claude(Hook.event("UserPromptSubmit", "A"))
        let only = facts(status: StatusReport(state: h.state, version: Identity.version, now: h.at))
        #expect(Doctor.verdict(only) == "Sonari needs attention: no Stop hook in 24 hours.")
        // An event whose hook is not installed is the Hooks row's, not this one's.
        let missing = facts("missing-events", status: StatusReport(state: h.state, version: Identity.version, now: h.at))
        #expect(statuses(missing)[2] == .ok)
    }

    /// An app up under a day with no hook yet is not evidence; a day of nothing is.
    @Test func freshAppHasNoneYet() {
        let h = Harness.booted()
        let fresh = facts(status: StatusReport(state: h.state, version: Identity.version, now: h.at + 600))
        #expect(Doctor.rows(fresh)[2] == Doctor.Row(name: "Last hooks", status: .ok, detail: "none yet"))
        let day = facts(status: StatusReport(state: h.state, version: Identity.version, now: h.state.startedAt! + 86_400))
        #expect(Doctor.verdict(day) == "Sonari needs attention: no UserPromptSubmit or Stop hook in 24 hours.")
        var again = h
        again.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        #expect(again.state.startedAt == h.state.startedAt)
    }

    /// An older app's status reply (no M4 fields) still decodes; the App row names the mismatch.
    @Test func olderAppStatusDecodes() throws {
        let m3 = """
            {"version":"0.3.0-m3","tier":"say","voice":"Test Voice","mode":"full","speaking":false,"hushed":false,
             "muted":false,"rate":200,"sessions":[]}
            """
        let r = try JSONDecoder().decode(StatusReport.self, from: Data(m3.utf8))
        #expect(r.lastHook == nil && r.now == nil && r.unregistered == nil)
        #expect(r.text == "Sonari 0.3.0-m3 · say engine · Test Voice\nMode full, 200 wpm. Idle.\nNo sessions.")
        let f = facts(status: r)
        #expect(Doctor.rows(f)[0] == Doctor.Row(name: "App", status: .warn, detail: "app runs 0.3.0-m3, not \(Identity.version)"))
        #expect(Doctor.rows(f)[4].status == .ok)
    }

    @Test func wrongMatcherInVerdict() {
        let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
            .replacingOccurrences(of: "\"AskUserQuestion|ExitPlanMode\"", with: "\"Bash\"")
        let f = DoctorFacts(status: report(), settings: Data(text.utf8), oldSonariLoaded: false, sandboxed: false)
        #expect(Doctor.verdict(f) == "Sonari needs attention: hook matcher differs from the block for PreToolUse.")
    }

    /// An unverifiable matcher alone is a warning; with a real fault the row still fails.
    @Test func anUnverifiableMatcherWarns() {
        let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
            .replacingOccurrences(of: "\"AskUserQuestion|ExitPlanMode\"", with: "\"Ask.*\"")
        let f = DoctorFacts(status: report(), settings: Data(text.utf8), oldSonariLoaded: false, sandboxed: false)
        #expect(Doctor.rows(f)[1] == Doctor.Row(name: "Hooks", status: .warn, detail: "can't verify the hook matcher for PreToolUse"))
        #expect(Doctor.hooksRow(.checked([Hooks.Problem(.matcherUnverified, "PreToolUse"), Hooks.Problem(.missing, "Stop")])).status == .fail)
    }

    @Test func failedUtteranceAndChords() {
        var h = Harness.booted()
        h.send(.say("a", "One."))
        h.send(.speech(.failed, utterance: h.state.inFlight!.id))
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.claude(Hook.event("Stop", "A"))
        let f = facts(status: StatusReport(state: h.state, version: Identity.version, now: h.at, unregistered: ["hush", "stop"]))
        #expect(statuses(f) == [.ok, .ok, .ok, .fail, .warn, .ok, .ok])
        #expect(Doctor.verdict(f) == "Sonari needs attention: last utterance failed; chords not registered: hush and stop.")
        // Nothing spoken yet is fine.
        let fresh = StatusReport(state: State(), version: Identity.version)
        #expect(Doctor.rows(facts(status: fresh))[3].status == .ok)
    }

    /// In the sandbox the checks are partial: the verdict says to rerun outside, first.
    @Test func sandboxOutranks() {
        let f = facts("missing-events", status: .some(nil), sandboxed: true)
        #expect(statuses(f)[5] == .unknown)
        #expect(Doctor.verdict(f) == "Sonari doctor ran in the sandbox and can't see everything; rerun it outside.")
    }

    /// Apps opened from the Dock get the token only from the login session
    /// (`launchctl getenv`); a shell's export line does not reach them.
    @Test func appTokenRow() {
        let ok = Doctor.Row(name: "App token", status: .ok, detail: "apps get the token")
        #expect(Doctor.rows(facts(appToken: ("abc", "abc")))[6] == ok)
        let lacks = Doctor.Row(name: "App token", status: .warn, detail: "apps lack the token, restart Sonari, then the Claude app")
        for t: (String?, String?) in [("old", "abc"), (nil, "abc"), (nil, nil), ("abc", nil)] {
            let f = facts(appToken: t)
            #expect(Doctor.rows(f)[6] == lacks, "\(t)")
            #expect(Doctor.verdict(f) == "Sonari needs attention: apps lack the token, restart Sonari, then the Claude app.")
            #expect(!(Doctor.text(f) + Doctor.verdict(f)).contains("abc"))
        }
        // Not asked (the sandbox, or a HOME not the account's): unknown, never a warning.
        let none = facts(appToken: nil)
        #expect(Doctor.rows(none)[6] == Doctor.Row(name: "App token", status: .unknown, detail: "not checked"))
        #expect(Doctor.verdict(none) == "Sonari is healthy.")
    }

    @Test func printedRows() {
        let text = Doctor.text(facts(old: true))
        let lines = text.split(separator: "\n")
        #expect(lines.count == 7)
        #expect(lines[0] == "ok    App: version \(Identity.version)")
        #expect(lines[5] == "warn  Sonari 0.x: Sonari 0.x still loaded")
        #expect(Doctor.text(facts(status: .some(nil))).contains("?     Last hooks: app not reachable"))
        #expect(Doctor.text(facts("missing-events")).contains("FAIL  Hooks: hooks missing for Stop and SessionEnd"))
    }

    @Test func lists() {
        #expect(Doctor.list(["A"]) == "A")
        #expect(Doctor.list(["A", "B"]) == "A and B")
        #expect(Doctor.list(["A", "B", "C"]) == "A, B and C")
        #expect(Doctor.list(["A", "B", "C", "D"], noun: "events") == "4 events")
    }
}
