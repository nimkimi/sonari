import Foundation

/// Speech engines, best first.
public enum Tier: String, Codable, Sendable, CaseIterable, Comparable {
    /// NSSpeechSynthesizer, only for a Siri system voice: macOS hides those from AVSpeech.
    case ns
    case av, say

    public static func < (a: Tier, b: Tier) -> Bool {
        allCases.firstIndex(of: a)! < allCases.firstIndex(of: b)!
    }

    /// Spoken in the startup line.
    public var spokenName: String {
        switch self {
        case .ns: "Siri engine"
        case .av: "modern engine"
        case .say: "say engine"
        }
    }
}

/// One voice as an engine lists it.
public struct VoiceEntry: Sendable, Equatable {
    public let tier: Tier
    public let name: String
    public let identifier: String

    public init(tier: Tier, name: String, identifier: String) {
        self.tier = tier
        self.name = name
        self.identifier = identifier
    }
}

/// The ladder for one configured voice: the tiers it can be spoken on, each with
/// the identifier to pass that engine.
public struct VoicePlan: Sendable, Equatable {
    public let requested: String?
    public let tiers: [Tier]
    public let identifiers: [Tier: String]

    public init(requested: String?, tiers: [Tier], identifiers: [Tier: String]) {
        self.requested = requested
        self.tiers = tiers
        self.identifiers = identifiers
    }

    /// The configured voice resolved nowhere and the system voice is used.
    public var fellBack: Bool { requested != nil && identifiers.isEmpty }

    public var spokenVoice: String { fellBack ? "system voice" : requested ?? "system voice" }
}

public enum VoiceResolver {
    /// "Ava (Premium)" and "ava" are the same voice; names are multi-word
    /// ("Test Voice"), so the whole name is compared, never the first token.
    public static func normalize(_ name: String) -> String {
        var n = name.trimmingCharacters(in: .whitespaces).lowercased()
        for suffix in [" (premium)", " (enhanced)"] where n.hasSuffix(suffix) {
            n.removeLast(suffix.count)
        }
        return n
    }

    /// The tiers that speak the system voice when given no identifier.
    static let systemTiers: [Tier] = [.av, .say]

    /// The voice picked in System Settings for `language`, from the preference's
    /// flat list: language, selection, language, selection.
    public static func systemVoice(selections: [Any], language: String) -> String? {
        for (key, value) in zip(selections, selections.dropFirst()) {
            guard let key = key as? String, language == key || language.hasPrefix(key + "-") else { continue }
            return (value as? [String: Any])?["voiceId"] as? String
        }
        return nil
    }

    public static func plan(for requested: String?, voices: [VoiceEntry], hiddenSystemVoice: String? = nil) -> VoicePlan {
        guard let requested, !requested.isEmpty else {
            guard let hidden = hiddenSystemVoice else { return VoicePlan(requested: nil, tiers: systemTiers, identifiers: [:]) }
            return VoicePlan(requested: nil, tiers: [.ns] + systemTiers, identifiers: [.ns: hidden])
        }
        let want = normalize(requested)
        let exact = requested.trimmingCharacters(in: .whitespaces).lowercased()
        // An exact name or identifier beats a normalized match; among
        // normalized matches the best quality wins, whatever the listing order.
        func score(_ v: VoiceEntry) -> Int? {
            if v.identifier == requested || v.name.lowercased() == exact { return 10 }
            guard normalize(v.name) == want else { return nil }
            let q = (v.name + " " + v.identifier).lowercased()
            return q.contains("premium") ? 2 : q.contains("enhanced") ? 1 : 0
        }
        var best: [Tier: (id: String, score: Int)] = [:]
        for v in voices {
            guard let sc = score(v), sc > (best[v.tier]?.score ?? -1) else { continue }
            best[v.tier] = (v.identifier, sc)
        }
        let ids = best.mapValues(\.id)
        let tiers = ids.isEmpty ? systemTiers : Tier.allCases.filter { ids[$0] != nil }
        return VoicePlan(requested: requested, tiers: tiers, identifiers: ids)
    }

    /// Parses `say -v '?'`: `<name words> <locale> # sample`. The name is
    /// everything before the locale token.
    public static func parseSayListing(_ output: String) -> [VoiceEntry] {
        output.split(separator: "\n").compactMap { line in
            guard let hash = line.range(of: " # ") ?? line.range(of: "#") else { return nil }
            let head = line[..<hash.lowerBound].split(separator: " ", omittingEmptySubsequences: true)
            guard head.count >= 2, isLocale(head.last!) else { return nil }
            let name = head.dropLast().joined(separator: " ")
            return VoiceEntry(tier: .say, name: name, identifier: name)
        }
    }

    static func isLocale(_ s: Substring) -> Bool {
        let parts = s.split(separator: "_")
        return parts.count >= 2 && parts[0].count >= 2 && parts[0].count <= 3 && parts[0].allSatisfy(\.isLowercase)
    }
}

/// Rate is words per minute everywhere in Sonari; each engine gets its own unit.
public enum RateMap {
    /// AVSpeech rate (0…1) measured against wpm (measured with Samantha compact).
    /// Below the first measured point the curve is an estimate.
    static let avPoints: [(wpm: Double, rate: Double)] = [
        (90, 0.40), (195, 0.50), (310, 0.60), (410, 0.70), (546, 0.80), (684, 0.90), (785, 1.0),
    ]

    public static func engineRate(wpm: Int, tier: Tier) -> Float {
        let w = Double(Config.clampRate(wpm))
        switch tier {
        case .ns, .say: return Float(w)
        case .av:
            // The clamp keeps w inside the measured span (90…785), so a
            // bracketing pair always exists.
            let hi = avPoints.firstIndex { $0.wpm >= w }!
            let (a, b) = (avPoints[hi - 1], avPoints[hi])
            return Float(a.rate + (w - a.wpm) / (b.wpm - a.wpm) * (b.rate - a.rate))
        }
    }
}
