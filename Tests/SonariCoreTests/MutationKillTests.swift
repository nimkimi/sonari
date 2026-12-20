import Foundation
import Testing
@testable import SonariCore

/// Tests that kill the survivors of the M1 hand mutation pass.
@Suite struct MutationKillTests {
    static let all = VoiceResolver.plan(for: nil, voices: [])

    @Test func oldestUnheardAcrossThreeSessions() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: .av, speak: false))
        h.send(.say("A", "a0"))
        h.send(.say("B", "b1"))
        h.finishCurrent()  // a0; A is empty, so b1 is next once A's grace runs out
        h.fire(\.isGrace)
        h.send(.say("C", "c2"))
        h.send(.say("A", "a3"))
        h.finishCurrent()  // b1; oldest unheard is c2, not a3
        h.fire(\.isGrace)
        #expect(h.state.inFlight?.text == "c2")
    }

    @Test func spokenCountIncrements() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: .av, speak: false))
        h.send(.say("A", "hi"))
        h.finishCurrent()
        #expect(h.state.sessions["A"]?.spoken == 1)
    }

    @Test func selfTestFailureRetestsNextTier() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: nil, speak: true))
        let fx = h.send(.speech(.failed, utterance: 1))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, system voice, say engine.", tier: .say)))
        #expect(!fx.contains { if case .settled = $0 { true } else { false } })
    }

    @Test func selfTestFailureAtFloorSettles() {
        var h = Harness()
        let one = VoicePlan(requested: "X", tiers: [.say], identifiers: [.say: "X"])
        h.send(.boot(plan: one, startTier: nil, speak: true))
        let fx = h.send(.speech(.failed, utterance: 1))
        #expect(fx.contains(.settled(.say)))
    }

    @Test func itemFailureSettlesOnNextTierAndSaysSo() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: .av, speak: false))
        h.send(.say("A", "x"))
        let fx = h.send(.speech(.failed, utterance: 1))
        #expect(fx.contains(.earcon(.failure)) && fx.contains(.settled(.say)))
        #expect(fx.contains(.speak(utterance: 2, text: "Speech failed.", tier: .say)))
    }

    @Test func itemFailureAtFloorDoesNotSettleAgain() {
        var h = Harness()
        let one = VoicePlan(requested: "X", tiers: [.say], identifiers: [.say: "X"])
        h.send(.boot(plan: one, startTier: nil, speak: false))
        h.send(.say("A", "x"))
        let fx = h.send(.speech(.failed, utterance: 1))
        #expect(!fx.contains { if case .settled = $0 { true } else { false } })
    }

    @Test func deadlineStepsDownOneTierNotToTheFloor() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: nil, speak: true))
        let fx = h.send(.timer(.startDeadline(utterance: 1)))
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, system voice, say engine.", tier: .say)))
    }

    @Test func duplicateOnlyLogsAndCounts() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: .av, speak: false))
        h.claude(Hook.display("A", "x\n", final: true))
        let before = h.state
        h.claude(Hook.display("A", "x\n", final: true))
        var expected = before
        expected.duplicates += 1
        expected.sessions["A"]!.lastEvent = h.at
        expected.now = h.at
        expected.lastActivity = h.at
        expected.lastHook["MessageDisplay"] = h.at
        #expect(h.state == expected)
    }

    // HTTP

    static func parse(_ s: String) -> HTTP.Parse { HTTP.parseHead(Array(s.utf8)) }

    @Test func headCapBoundaries() {
        let prefix = Array("GET /x HTTP/1.1\r\nA: ".utf8)
        func head(total: Int) -> [UInt8] {
            prefix + [UInt8](repeating: 97, count: total - prefix.count - 4) + HTTP.crlfcrlf
        }
        if case .complete = HTTP.parseHead(head(total: HTTP.headCap)) {} else { Issue.record("head of exactly the cap must parse") }
        #expect(HTTP.parseHead(head(total: HTTP.headCap + 1)) == .tooLarge)
        #expect(HTTP.parseHead([UInt8](repeating: 97, count: HTTP.headCap - 1)) == .incomplete)
        #expect(HTTP.parseHead([UInt8](repeating: 97, count: HTTP.headCap)) == .tooLarge)
        #expect(HTTP.headCap == 16 * 1024 && HTTP.bodyCap == 8 * 1024 * 1024)
    }

    @Test func twoHostHeadersRejected() {
        #expect(HTTPTests.verdict(headers: HTTPTests.good + ["Host: 127.0.0.1:47780"]) == .reject(status: 403, reason: "host"))
    }

    @Test func lengthDigitsBound() {
        let base = Array(HTTPTests.good.prefix(3))
        #expect(HTTPTests.verdict(headers: base + ["Content-Length: 000000000012"]) == .accept(length: 12, drain: false))
        #expect(HTTPTests.verdict(headers: base + ["Content-Length: 0000000000013"]) == .reject(status: 403, reason: "length"))
    }

    @Test func requestLineShape() {
        #expect(Self.parse("POST /say HTTP/1.1 extra\r\n\r\n") == .malformed)
        #expect(Self.parse(" /say HTTP/1.1\r\n\r\n") == .malformed)
    }

    // Config, Speech, Status

    @Test func emptyVoiceStaysNil() {
        #expect(Config.decode(Data(#"{"voice":""}"#.utf8)).voice == nil)
    }

    @Test func localeParsing() {
        #expect(VoiceResolver.parseSayListing("en_US    # x").isEmpty)
        #expect(VoiceResolver.parseSayListing("Foo a_US # x").isEmpty)
        #expect(VoiceResolver.parseSayListing("Foo abcd_US # x").isEmpty)
        #expect(VoiceResolver.parseSayListing("Sin-ji yue_CN # x").count == 1)
        #expect(VoiceResolver.parseSayListing("Fred en_US # x").count == 1)
    }

    @Test func noDroppedClauseWhenNothingDropped() {
        var h = Harness()
        h.send(.boot(plan: Self.all, startTier: .av, speak: false))
        h.send(.say("A", "x"))
        #expect(!StatusReport(state: h.state, version: "v").text.contains("dropped"))
        h.send(.speech(.failed, utterance: 1))
        #expect(StatusReport(state: h.state, version: "v").text.contains("1 dropped"))
    }

    // Second pass, on the rewritten reducer and resolver.

    static let testVoice = VoiceResolver.plan(for: "Test Voice", voices: [
        VoiceEntry(tier: .av, name: "Test Voice", identifier: "av.testvoice"),
        VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice"),
    ])

    @Test func finishDeadlineIsPerChar() {
        #expect(State.finishDeadline(for: "abcd") == 4 * 0.6 + 5)
    }

    @Test func failingNoticeStepsDownAndSettles() {
        var h = Harness()
        h.boot()
        h.send(.notice("x"))  // speaks as 2, on av
        let fx = h.send(.speech(.failed, utterance: 2))
        #expect(h.state.tier == .say && fx.contains(.settled(.say)) && h.state.notices.isEmpty)
    }

    @Test func failedSelfTestRetestsWithoutNotice() {
        var h = Harness()
        h.send(.boot(plan: Self.testVoice, startTier: nil, speak: true))
        let fx = h.send(.speech(.failed, utterance: 1))
        #expect(h.state.notices.isEmpty)
        #expect(fx.contains(.speak(utterance: 2, text: "Sonari ready, Test Voice, say engine.", tier: .say)))
    }

    @Test func pendingSelfTestBeatsQueuedNotice() {
        var h = Harness()
        h.boot()
        h.send(.say("a", "a1"))
        h.send(.boot(plan: Self.testVoice, startTier: nil, speak: true))  // waits for a1
        let fx = h.send(.speech(.failed, utterance: 2))
        #expect(fx.contains { if case let .speak(_, t, _) = $0 { t.hasPrefix("Sonari ready") } else { false } })
    }

    @Test func silentSelfTestIsLogged() {
        var h = Harness()
        h.send(.boot(plan: Self.testVoice, startTier: nil, speak: true))
        h.send(.speech(.started, utterance: 1))
        let fx = h.send(.speech(.finished(words: 0), utterance: 1))
        #expect(fx.contains(.log("selftest-silent av")))
    }

    @Test func wordCountSplitsOnAnyWhitespace() {
        #expect(wordCount("a\nb\tc  d") == 4)
    }

    @Test func voiceQualityRanking() {
        func pick(_ names: [String]) -> String? {
            VoiceResolver.plan(for: "ava (enhanced) x", voices: names.map { VoiceEntry(tier: .av, name: $0, identifier: "id.\($0)") })
                .identifiers[.av]
        }
        func pickAva(_ names: [String]) -> String? {
            VoiceResolver.plan(for: "Ava (Enhanced) ", voices: names.map { VoiceEntry(tier: .av, name: $0, identifier: "id.\($0)") })
                .identifiers[.av]
        }
        #expect(pick(["Ava"]) == nil)
        // "Ava (Enhanced) " (trailing space) is a normalized match only, so quality decides.
        #expect(pickAva(["Ava", "Ava (Enhanced)x"]) == "id.Ava")
        #expect(pickAva(["Ava (Premium)", "Ava"]) == "id.Ava (Premium)")
        #expect(pickAva(["Ava", "Ava (Premium)"]) == "id.Ava (Premium)")
    }

    /// Only normalized matches (no exact one): premium > enhanced > plain,
    /// whatever the listing order.
    @Test func qualityOrderAmongNormalizedMatches() {
        func pick(_ request: String, _ names: [String]) -> String? {
            VoiceResolver.plan(for: request, voices: names.map { VoiceEntry(tier: .av, name: $0, identifier: "id.\($0)") })
                .identifiers[.av]
        }
        for names in [["Ava (Enhanced)", "Ava (Premium)"], ["Ava (Premium)", "Ava (Enhanced)"]] {
            #expect(pick("ava", names) == "id.Ava (Premium)")
        }
        for names in [["Ava", "Ava (Enhanced)"], ["Ava (Enhanced)", "Ava"]] {
            #expect(pick("Ava (Premium)", names) == "id.Ava (Enhanced)")
        }
    }

    @Test func plainNormalizedMatchResolves() {
        let p = VoiceResolver.plan(for: "ava (enhanced)", voices: [VoiceEntry(tier: .say, name: "Ava", identifier: "Ava")])
        #expect(p.identifiers[.say] == "Ava" && !p.fellBack)
    }
}
