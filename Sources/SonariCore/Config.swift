import Foundation

public enum Mode: String, Codable, Sendable, CaseIterable {
    case full, finals, alerts
}

/// The only persisted state. Five keys.
public struct Config: Equatable, Sendable {
    public static let rateRange = 100...400

    public var voice: String?
    public var rate: Int
    public var mode: Mode
    public var earcons: [String: String]
    public var keys: [String: String]

    public init(voice: String? = nil, rate: Int = 200, mode: Mode = .full,
                earcons: [String: String] = Config.defaultEarcons, keys: [String: String] = [:]) {
        self.voice = voice
        self.rate = Config.clampRate(rate)
        self.mode = mode
        self.earcons = earcons
        self.keys = keys
    }

    public static let defaultEarcons = ["done": "Tink", "failure": "Sosumi", "needsYou": "Funk"]

    /// The sound named for `e`; empty for none.
    public func earcon(_ e: Earcon) -> String { earcons[e.rawValue] ?? "" }

    public static func clampRate(_ wpm: Int) -> Int {
        min(max(wpm, rateRange.lowerBound), rateRange.upperBound)
    }

    /// Lenient: a missing, corrupt or wrongly typed key falls back to its default,
    /// so one bad value never costs the others.
    public static func decode(_ data: Data) -> Config {
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return Config() }
        var c = Config()
        if let v = obj["voice"] as? String, !v.isEmpty { c.voice = v }
        if let r = obj["rate"] as? Int { c.rate = clampRate(r) }
        if let m = obj["mode"] as? String, let mode = Mode(rawValue: m) { c.mode = mode }
        if let e = obj["earcons"] as? [String: String] { c.earcons = defaultEarcons.merging(e) { _, new in new } }
        if let k = obj["keys"] as? [String: String] { c.keys = k }
        return c
    }

    public func encode() -> Data {
        var obj: [String: Any] = ["rate": rate, "mode": mode.rawValue, "earcons": earcons, "keys": keys]
        if let voice { obj["voice"] = voice }
        // Safe: every value is a JSON type.
        return try! JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys])
    }
}
