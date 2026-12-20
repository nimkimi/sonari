import Foundation
import Testing
@testable import SonariCore

/// A settings fixture from `Tests/Fixtures/settings/`.
func settingsFixture(_ name: String) -> Data {
    FileManager.default.contents(atPath: "Tests/Fixtures/settings/\(name).json")!
}

func jsonObject(_ data: Data) -> NSDictionary {
    try! JSONSerialization.jsonObject(with: data) as! NSDictionary
}

@Suite struct HooksBlockTests {
    /// The block, transcribed by hand into the fixture.
    @Test func blockIsTheSpecBlock() {
        #expect(NSDictionary(dictionary: Hooks.block) == jsonObject(settingsFixture("hooks-block")))
        #expect(jsonObject(Data(Hooks.json.utf8)) == jsonObject(settingsFixture("hooks-block")))
    }

    /// Every event the adapter reads has an http hook, and nothing else does.
    @Test func httpEventsAreTheAdaptersEvents() {
        #expect(Hooks.httpEvents == ClaudeAdapter.known)
        #expect(Hooks.events.map(\.name).count == 15)
        #expect(Set(Hooks.events.map(\.name)) == ClaudeAdapter.known.union(["SessionStart"]))
    }

    /// Every entry sets a timeout; Claude's defaults are 600 s and 30 s.
    @Test func everyHookHasATimeout() {
        let hooks = Hooks.block["hooks"] as! [String: [[String: Any]]]
        for (event, groups) in hooks {
            for group in groups {
                for hook in group["hooks"] as! [[String: Any]] {
                    #expect(hook["timeout"] as? Int == 2, "\(event)")
                }
            }
        }
    }

    /// The token is read from the environment; the block has no token input at all.
    @Test func tokenNeverPrinted() {
        let text = Hooks.text
        #expect(text.contains("\"X-Sonari-Token\" : \"$SONARI_TOKEN\""))
        // No 64-character hex run (a real token) anywhere.
        let hex = text.split { !$0.isHexDigit }.map(\.count).max() ?? 0
        #expect(hex < 32)
        #expect(text.components(separatedBy: "$SONARI_TOKEN").count - 1 == 14)
    }

    @Test func textEndsWithExportAndSandboxEntry() {
        let lines = Hooks.text.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        #expect(lines.suffix(2) == ["export SONARI_TOKEN=\"$(cat ~/.sonari/token)\"",
                                    "sandbox.network.allowedDomains: \"127.0.0.1:47780\""])
        #expect(Hooks.allowedDomain == "127.0.0.1:47780")
        #expect(Hooks.text.hasPrefix(Hooks.json))
        #expect(Hooks.pingCommand == "$HOME/.sonari/bin/sonari ping")
        #expect(!Hooks.json.contains("\\/"))
    }
}

@Suite struct HooksDiffTests {
    @Test func completeHasNoProblems() {
        #expect(Hooks.problems(settingsFixture("complete")) == [])
        #expect(Hooks.problems(settingsFixture("hooks-block")) == [])
    }

    @Test func missingEvents() {
        #expect(Hooks.problems(settingsFixture("missing-events")) == [.init(.missing, "Stop"), .init(.missing, "SessionEnd")])
    }

    @Test func wrongPortIsWrongURL() {
        let p = Hooks.problems(settingsFixture("wrong-port"))!
        #expect(p.count == 14 && p.allSatisfy { $0.kind == .wrongURL })
        #expect(p.map(\.event) == Hooks.events.map(\.name).filter(Hooks.httpEvents.contains))
    }

    @Test func literalTokenIsATokenProblem() {
        let p = Hooks.problems(settingsFixture("literal-token"))!
        #expect(p.count == 14 && p.allSatisfy { $0.kind == .token })
    }

    /// `$SONARI_TOKEN` is substituted only when `allowedEnvVars` lists it.
    @Test func tokenNotAllowedIsATokenProblem() {
        let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
            .replacingOccurrences(of: "\"SONARI_TOKEN\",", with: "")
        #expect(Hooks.problems(Data(text.utf8))?.allSatisfy { $0.kind == .token } == true)
        #expect(Hooks.problems(Data(text.utf8))?.count == 14)
    }

    /// The right URL with no token header is ours, and its token is wrong.
    @Test func urlWithoutTokenHeader() {
        let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
            .replacingOccurrences(of: "\"X-Sonari-Token\": \"$SONARI_TOKEN\",", with: "")
        let p = Hooks.problems(Data(text.utf8))!
        #expect(p.count == 14 && p.allSatisfy { $0.kind == .token })
    }

    /// URL and token are judged on one hook, not across two.
    @Test func urlAndTokenOnTheSameHook() {
        let wrongURL: [String: Any] = ["type": "http", "url": "http://127.0.0.1:1/claude", "timeout": 2,
                                       "headers": ["X-Sonari-Token": "$SONARI_TOKEN"], "allowedEnvVars": ["SONARI_TOKEN"]]
        let literal: [String: Any] = ["type": "http", "url": Hooks.url, "timeout": 2, "headers": ["X-Sonari-Token": "abc"]]
        let s: [String: Any] = ["hooks": ["UserPromptSubmit": [["hooks": [wrongURL, literal]]]]]
        let p = Hooks.problems(try! JSONSerialization.data(withJSONObject: s))!
        #expect(p.first { $0.event == "UserPromptSubmit" } == .init(.token, "UserPromptSubmit"))
    }

    /// The http hook under another group's matcher (say Bash) never sees the questions.
    @Test func wrongMatcher() {
        let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
            .replacingOccurrences(of: "\"AskUserQuestion|ExitPlanMode\"", with: "\"Bash\"")
        #expect(Hooks.problems(Data(text.utf8)) == [.init(.matcher, "PreToolUse")])
        var s = jsonObject(settingsFixture("hooks-block")) as! [String: Any]
        var hooks = s["hooks"] as! [String: Any]
        hooks["Notification"] = hooks["MessageDisplay"]
        s["hooks"] = hooks
        // A group with no matcher receives every notification: it covers the block's.
        #expect(Hooks.problems(try! JSONSerialization.data(withJSONObject: s)) == [])
    }

    /// The group holding Sonari's hook in the complete fixture.
    func sonariGroup(_ groups: [[String: Any]]) -> Int {
        groups.firstIndex { ($0["hooks"] as! [[String: Any]]).contains { $0["url"] as? String == Hooks.url } }!
    }

    /// The complete fixture with the matcher of `event`'s Sonari group replaced (nil removes it).
    func withMatcher(_ event: String, _ matcher: String?) -> [Hooks.Problem] {
        var s = jsonObject(settingsFixture("complete")) as! [String: Any]
        var hooks = s["hooks"] as! [String: Any]
        var groups = hooks[event] as! [[String: Any]]
        groups[sonariGroup(groups)]["matcher"] = matcher
        hooks[event] = groups
        s["hooks"] = hooks
        return Hooks.problems(try! JSONSerialization.data(withJSONObject: s))!
    }

    /// No matcher, "" and "*" receive every event: broader than the block, never a fault.
    @Test func aBroaderMatcherCovers() {
        for m in [nil, "", "*"] {
            #expect(withMatcher("PreToolUse", m) == [], "\(m ?? "nil")")
            #expect(withMatcher("Notification", m) == [], "\(m ?? "nil")")
            #expect(withMatcher("PostToolUse", m) == [], "\(m ?? "nil")")
        }
    }

    /// A plain alternation covers when it names every name the block names, in any order.
    @Test func aSupersetAlternationCovers() {
        #expect(withMatcher("PreToolUse", "ExitPlanMode|AskUserQuestion") == [])
        #expect(withMatcher("PreToolUse", "Bash|AskUserQuestion|ExitPlanMode") == [])
        #expect(withMatcher("PreToolUse", "AskUserQuestion") == [.init(.matcher, "PreToolUse")])
        #expect(withMatcher("Notification", "permission_prompt|elicitation_dialog") == [.init(.matcher, "Notification")])
    }

    /// Two groups that each name part of the block cover it together.
    @Test func groupsCoverTogether() {
        var s = jsonObject(settingsFixture("complete")) as! [String: Any]
        var hooks = s["hooks"] as! [String: Any]
        let groups = hooks["PreToolUse"] as! [[String: Any]]
        var a = groups[sonariGroup(groups)]
        var b = a
        a["matcher"] = "AskUserQuestion"
        b["matcher"] = "ExitPlanMode"
        hooks["PreToolUse"] = [a, b]
        s["hooks"] = hooks
        #expect(Hooks.problems(try! JSONSerialization.data(withJSONObject: s)) == [])
    }

    /// The block hears every PostToolUse; a group under "Edit" hears only edits.
    @Test func aMatcherOnAnAllEventsHookNarrows() {
        #expect(withMatcher("PostToolUse", "Edit") == [.init(.matcher, "PostToolUse")])
        #expect(withMatcher("PostToolUse", "Edit|Write") == [.init(.matcher, "PostToolUse")])
    }

    /// A regex is not evaluated: it is flagged as unverifiable, not as wrong.
    @Test func aRegexMatcherCannotBeVerified() {
        #expect(withMatcher("PreToolUse", "Ask.*|ExitPlan.*") == [.init(.matcherUnverified, "PreToolUse")])
        #expect(withMatcher("PostToolUse", ".*") == [.init(.matcherUnverified, "PostToolUse")])
        #expect(withMatcher("PreToolUse", "AskUserQuestion||ExitPlanMode") == [.init(.matcherUnverified, "PreToolUse")])
    }

    @Test func pingMissing() {
        var s = jsonObject(settingsFixture("hooks-block")) as! [String: Any]
        var hooks = s["hooks"] as! [String: Any]
        hooks["SessionStart"] = nil
        hooks["Stop"] = hooks["MessageDisplay"]
        s["hooks"] = hooks
        let data = try! JSONSerialization.data(withJSONObject: s)
        #expect(Hooks.problems(data) == [.init(.ping, "Stop"), .init(.ping, "SessionStart")])
    }

    /// A ping written with `~` or an absolute home still counts.
    @Test func pingPathSpellings() {
        for command in ["~/.sonari/bin/sonari ping", "/Users/x/.sonari/bin/sonari ping"] {
            let text = String(decoding: settingsFixture("complete"), as: UTF8.self)
                .replacingOccurrences(of: "$HOME/.sonari/bin/sonari ping", with: command)
            #expect(Hooks.problems(Data(text.utf8)) == [], "\(command)")
        }
        // A ping into another app's folder is not ours.
        for dir in [".sonari-x", ".other"] {
            let other = String(decoding: settingsFixture("complete"), as: UTF8.self)
                .replacingOccurrences(of: "$HOME/.sonari/bin/sonari ping", with: "$HOME/\(dir)/bin/sonari ping")
            #expect(Hooks.problems(Data(other.utf8)) == [.init(.ping, "Stop"), .init(.ping, "SessionStart")], "\(dir)")
        }
    }

    @Test func noHooksAtAll() {
        #expect(Hooks.problems(Data("{\"model\":\"opus\"}".utf8))?.count == 16)
        #expect(Hooks.problems(Data("{}".utf8))?.allSatisfy { $0.kind == .missing || $0.kind == .ping } == true)
        #expect(Hooks.problems(Data("not json".utf8)) == nil)
        #expect(Hooks.problems(Data("[1]".utf8)) == nil)
    }
}
