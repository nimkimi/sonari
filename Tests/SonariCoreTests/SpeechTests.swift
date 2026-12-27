import Foundation
import Testing
@testable import SonariCore

@Suite struct SpeechTests {
    static let listing = """
    Albert              en_US    # Hello! My name is Albert.
    Eddy (English (US)) en_US    # Hello! My name is Eddy.
    Test Voice             en_US    # Hello! My name is Test Voice.
    Ava (Premium)       en_US    # Hello! My name is Ava.
    Shelley (Norwegian Bokmål (Norway)) nb_NO    # Hei! Jeg heter Shelley.
    not a voice line
    """

    @Test func sayListingKeepsMultiWordNames() {
        let names = VoiceResolver.parseSayListing(Self.listing).map(\.name)
        #expect(names == ["Albert", "Eddy (English (US))", "Test Voice", "Ava (Premium)", "Shelley (Norwegian Bokmål (Norway))"])
    }

    @Test func resolvesAcrossTiersInLadderOrder() {
        let voices = VoiceResolver.parseSayListing(Self.listing) + [
            VoiceEntry(tier: .av, name: "Samantha", identifier: "com.apple.voice.compact.en-US.Samantha"),
            VoiceEntry(tier: .av, name: "Ava", identifier: "com.apple.voice.premium.en-US.Ava"),
        ]
        let plan = VoiceResolver.plan(for: "test voice", voices: voices)
        #expect(plan.tiers == [.say])
        #expect(plan.identifiers[.say] == "Test Voice")
        #expect(VoiceResolver.plan(for: "Ava", voices: voices).tiers == [.av, .say])
        #expect(!plan.fellBack)
        #expect(plan.spokenVoice == "test voice")
    }

    @Test func qualitySuffixIsIgnored() {
        let plan = VoiceResolver.plan(for: "Ava", voices: VoiceResolver.parseSayListing(Self.listing))
        #expect(plan.identifiers[.say] == "Ava (Premium)")
        #expect(VoiceResolver.normalize("Ava (Enhanced) ") == "ava")
    }

    @Test func bestQualityWinsWhateverTheListingOrder() {
        let v = [VoiceEntry(tier: .av, name: "Ava", identifier: "com.apple.voice.compact.en-US.Ava"),
                 VoiceEntry(tier: .av, name: "Ava (Premium)", identifier: "com.apple.voice.premium.en-US.Ava"),
                 VoiceEntry(tier: .av, name: "Ava (Enhanced)", identifier: "com.apple.voice.enhanced.en-US.Ava")]
        #expect(VoiceResolver.plan(for: "Ava (Premium)", voices: v).identifiers[.av] == "com.apple.voice.premium.en-US.Ava")
        #expect(VoiceResolver.plan(for: "Ava", voices: v).identifiers[.av] == "com.apple.voice.compact.en-US.Ava")
        #expect(VoiceResolver.plan(for: "ava (enhanced)", voices: v).identifiers[.av] == "com.apple.voice.enhanced.en-US.Ava")
        let noPlain = Array(v.dropFirst())
        #expect(VoiceResolver.plan(for: "Ava", voices: noPlain).identifiers[.av] == "com.apple.voice.premium.en-US.Ava")
    }

    @Test func firstTokenDoesNotMatch() {
        let plan = VoiceResolver.plan(for: "Eddy", voices: VoiceResolver.parseSayListing(Self.listing))
        #expect(plan.fellBack)
    }

    @Test func identifierAlsoMatches() {
        let v = [VoiceEntry(tier: .av, name: "Samantha", identifier: "com.apple.voice.compact.en-US.Samantha")]
        #expect(VoiceResolver.plan(for: "com.apple.voice.compact.en-US.Samantha", voices: v).tiers == [.av])
    }

    @Test func unknownVoiceFallsBackToAllTiers() {
        let plan = VoiceResolver.plan(for: "Nobody", voices: VoiceResolver.parseSayListing(Self.listing))
        #expect(plan.fellBack && plan.tiers == [.av, .say] && plan.spokenVoice == "system voice")
    }

    @Test func noVoiceUsesSystemVoice() {
        let plan = VoiceResolver.plan(for: nil, voices: [])
        #expect(!plan.fellBack && plan.tiers == [.av, .say] && plan.spokenVoice == "system voice")
        #expect(VoiceResolver.plan(for: "", voices: []).requested == nil)
    }

    @Test func hiddenSystemVoiceLeadsTheLadder() {
        let siri = "com.apple.siri.natural.Aaron"
        let plan = VoiceResolver.plan(for: nil, voices: [], hiddenSystemVoice: siri)
        #expect(plan.tiers == [.ns, .av, .say] && plan.identifiers == [.ns: siri] && !plan.fellBack)
        // A voice he picked wins over the system voice.
        let ava = [VoiceEntry(tier: .av, name: "Ava", identifier: "ava")]
        #expect(VoiceResolver.plan(for: "Ava", voices: ava, hiddenSystemVoice: siri).tiers == [.av])
    }

    @Test func systemVoiceIsReadForTheCurrentLanguage() {
        let list: [Any] = ["nb", ["voiceId": "nora"], "en", ["voiceId": "aaron"]]
        #expect(VoiceResolver.systemVoice(selections: list, language: "en-US") == "aaron")
        #expect(VoiceResolver.systemVoice(selections: list, language: "nb-NO") == "nora")
        #expect(VoiceResolver.systemVoice(selections: list, language: "fr-FR") == nil)
        #expect(VoiceResolver.systemVoice(selections: ["en"], language: "en-US") == nil)
        #expect(VoiceResolver.systemVoice(selections: [], language: "en-US") == nil)
    }

    @Test func firstOfEqualMatchesWins() {
        let v = [VoiceEntry(tier: .say, name: "Ava", identifier: "first"), VoiceEntry(tier: .say, name: "Ava", identifier: "second")]
        #expect(VoiceResolver.plan(for: "Ava", voices: v).identifiers[.say] == "first")
    }

    @Test func wpmPassesThroughForSay() {
        #expect(RateMap.engineRate(wpm: 225, tier: .say) == 225)
        #expect(RateMap.engineRate(wpm: 225, tier: .ns) == 225)
        #expect(RateMap.engineRate(wpm: 50, tier: .say) == 100)
        #expect(RateMap.engineRate(wpm: 900, tier: .say) == 400)
    }

    @Test func avRateInterpolatesMeasuredPoints() {
        #expect(RateMap.engineRate(wpm: 195, tier: .av) == 0.5)
        #expect(RateMap.engineRate(wpm: 310, tier: .av) == 0.6)
        #expect(abs(RateMap.engineRate(wpm: 250, tier: .av) - 0.5478) < 0.001)
        // Clamped to 100…400 first.
        #expect(abs(RateMap.engineRate(wpm: 100, tier: .av) - 0.4095) < 0.001)
        #expect(abs(RateMap.engineRate(wpm: 1000, tier: .av) - 0.69) < 0.001)
    }

    @Test func avRateIsMonotonic() {
        var last: Float = 0
        for w in Config.rateRange {
            let r = RateMap.engineRate(wpm: w, tier: .av)
            #expect(r >= last)
            last = r
        }
    }

    @Test func tierOrder() {
        #expect(Tier.allCases == [.ns, .av, .say] && Tier.av < Tier.say)
        #expect(Tier.allCases.map(\.spokenName) == ["Siri engine", "modern engine", "say engine"])
    }
}

@Suite struct ConfigTests {
    @Test func defaults() {
        let c = Config()
        #expect(c.voice == nil && c.rate == 200 && c.mode == .full && c.earcons["done"] == "Tink")
        #expect(c.earcons["failure"] == "Sosumi" && c.earcons["needsYou"] != "Glass")
    }

    @Test func roundTrip() {
        let c = Config(voice: "Test Voice", rate: 225, mode: .finals, earcons: ["done": "Pop"], keys: ["hush": "ctrl+cmd+s"])
        #expect(Config.decode(c.encode()) == Config(voice: "Test Voice", rate: 225, mode: .finals,
                                                     earcons: Config.defaultEarcons.merging(["done": "Pop"]) { $1 },
                                                     keys: ["hush": "ctrl+cmd+s"]))
    }

    @Test func badValuesFallBackOneByOne() {
        let c = Config.decode(Data(#"{"voice": 3, "rate": "fast", "mode": "loud", "earcons": [1], "keys": {"a": 1}}"#.utf8))
        #expect(c == Config())
        let partial = Config.decode(Data(#"{"rate": 999, "mode": "alerts"}"#.utf8))
        #expect(partial.rate == 400 && partial.mode == .alerts && partial.voice == nil)
    }

    @Test func corruptFileGivesDefaults() {
        #expect(Config.decode(Data("not json".utf8)) == Config())
        #expect(Config.decode(Data("[]".utf8)) == Config())
    }

    @Test func clampBounds() {
        #expect(Config.clampRate(99) == 100 && Config.clampRate(100) == 100)
        #expect(Config.clampRate(400) == 400 && Config.clampRate(401) == 400)
        #expect(Config(rate: 10).rate == 100)
    }

    @Test func encodeIsStableAndOmitsNilVoice() {
        let s = String(decoding: Config().encode(), as: UTF8.self)
        #expect(!s.contains("voice"))
        #expect(s.firstRange(of: "earcons")!.lowerBound < s.firstRange(of: "rate")!.lowerBound)
    }
}

@Suite struct StatusTests {
    @Test func reportListsSessionsInOrder() {
        var h = Harness()
        h.boot(VoiceResolver.plan(for: "Test Voice", voices: [VoiceEntry(tier: .say, name: "Test Voice", identifier: "Test Voice")]))
        h.claude(Hook.display("x", "One.\nTwo.\n", cwd: "/p/web"))
        h.claude(Hook.display("y", "Three.\n", cwd: "/p/api"))
        h.send(.agent(.direct("Four.")))
        let r = StatusReport(state: h.state, version: "v")
        #expect(r.tier == "say" && r.voiceIdentifier == "Test Voice" && r.speaking && r.mode == "full")
        #expect(r.sessions.map(\.number) == [1, 2, nil] && r.sessions.map(\.queued) == [2, 1, 1])
        #expect(r.text == """
            Sonari v · say engine · Test Voice (Test Voice)
            Mode full, 200 wpm. Speaking.
            Session 1, web (full): 2 queued, 0 spoken
            Session 2, api (full): 1 queued, 0 spoken
            say (direct): 1 queued, 0 spoken
            Hooks: MessageDisplay just now.
            """)
    }

    @Test func idleWithNoSessions() {
        let r = StatusReport(state: State(), version: "v")
        #expect(r.text == "Sonari v · av engine · system voice\nMode full, 200 wpm. Idle.\nNo sessions.")
    }

    @Test func identityPaths() {
        let p = Paths(home: "/h")
        #expect(p.appDir == "/h/.sonari" && p.token == "/h/.sonari/token")
        #expect(p.log == "/h/Library/Logs/sonari.log" && Identity.port == 47780)
    }
}
