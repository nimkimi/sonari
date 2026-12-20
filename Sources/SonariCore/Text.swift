import Foundation

/// Markdown to speakable text, one line at a time (a port of Sonari 0.x's cleaner;
/// every rule is line-local, so lines can be cleaned as they arrive).
public enum Text {
    private static func rx(_ p: String) -> NSRegularExpression { try! NSRegularExpression(pattern: p) }
    // Order matters: links before bare URLs, so a link's URL is gone first.
    private static let rules: [(NSRegularExpression, String)] = [
        (rx(#"\[([^\]]+)\]\([^)]+\)"#), "$1"),
        (rx("`([^`]*)`"), "$1"),
        (rx(#"^#{1,6}\s+"#), ""),
        (rx(#"^[-*+]\s+"#), ""),
        (rx(#"^(\d+)[.)]\s+"#), "$1, "),
        // Twice, to peel ***x***; underscores only at word edges, so snake_case survives.
        (rx(#"(\*{1,3})([^*]+)\1"#), "$2"),
        (rx(#"(\*{1,3})([^*]+)\1"#), "$2"),
        (rx(#"(?<!\w)(_{1,3})([^_]+)\1(?!\w)"#), "$2"),
        (rx(#"https?://\S+"#), "link"),
        (rx(#"\s+"#), " "),
    ]
    private static let tableSeparator = rx(#"^\|?[\s:|-]*-{3,}[\s:|-]*\|?$"#)

    /// Characters no rule can match: a line made only of these is already clean.
    private static let plain = Set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ .,;!?'\"()")

    public static func normalize(_ line: String) -> String {
        var t = line.trimmingCharacters(in: .whitespaces)
        // Fast path: most prose lines need no regex pass (the reply waits on this).
        if t.allSatisfy(plain.contains) && !t.contains("  ") { return t }
        if t.hasPrefix("|") {
            t = t.split(separator: "|").map { $0.trimmingCharacters(in: .whitespaces) }
                .filter { !$0.isEmpty }.joined(separator: ", ")
        }
        for (re, template) in rules {
            t = re.stringByReplacingMatches(in: t, range: NSRange(t.startIndex..., in: t), withTemplate: template)
        }
        return t.trimmingCharacters(in: .whitespaces)
    }

    static func isTableSeparator(_ t: String) -> Bool {
        tableSeparator.firstMatch(in: t, range: NSRange(t.startIndex..., in: t)) != nil
    }

    static func isListItem(_ t: String) -> Bool {
        if let f = t.first, "-*+".contains(f) { return t.dropFirst().first == " " }
        let digits = t.prefix { $0.isNumber }
        guard !digits.isEmpty else { return false }
        let rest = t.dropFirst(digits.count)
        return (rest.first == "." || rest.first == ")") && rest.dropFirst().first == " "
    }

    /// A chunk with no letter or digit (a stray "-" or ".") is not spoken.
    static func speakable(_ t: String) -> Bool { t.contains { $0.isLetter || $0.isNumber } }
}

/// Builds sentences from one message's batches (whole lines; the final batch
/// may end mid-line). A blank line, heading, list item or table row ends a
/// chunk; a fence becomes "N-line <lang> code block".
public struct Assembler: Sendable, Equatable {
    /// Cleaned text of the open chunk not yet spoken.
    var chunk: [Character] = []
    /// Where the next sentence-end scan starts: earlier characters hold none.
    var scanned = 0
    var fence: Fence?

    struct Fence: Sendable, Equatable {
        let lang: String
        var lines = 0
    }

    public init() {}

    public var hasPartial: Bool { !chunk.isEmpty }

    public mutating func feed(_ delta: String, final: Bool) -> [String] {
        var out: [String] = []
        var lines = delta.components(separatedBy: "\n")
        if lines.last == "" { lines.removeLast() }
        for line in lines { add(line, &out) }
        if final {
            if let f = fence { out.append(Assembler.summary(f)); fence = nil }
            out += flush()
        }
        return out
    }

    /// A whole message at once (Stop's text, `sonari say`).
    public static func sentences(in text: String) -> [String] {
        var a = Assembler()
        return a.feed(text, final: true)
    }

    /// Emits the partial sentence; the message stays open.
    public mutating func flush() -> [String] {
        let text = String(chunk).trimmingCharacters(in: .whitespaces)
        (chunk, scanned) = ([], 0)
        return Text.speakable(text) ? [text] : []
    }

    private mutating func add(_ line: String, _ out: inout [String]) {
        let t = line.trimmingCharacters(in: .whitespaces)
        if let f = fence {
            if t.hasPrefix("```") { out.append(Assembler.summary(f)); fence = nil } else { fence!.lines += 1 }
            return
        }
        if t.hasPrefix("```") {
            out += flush()
            fence = Fence(lang: String(t.dropFirst(3)).trimmingCharacters(in: .whitespaces))
            return
        }
        if t.isEmpty { out += flush(); return }
        if Text.isTableSeparator(t) { return }
        let ownLine = t.hasPrefix("#") || t.hasPrefix("|")
        if ownLine || Text.isListItem(t) { out += flush() }
        let clean = Text.normalize(t)
        if !chunk.isEmpty && !clean.isEmpty { chunk.append(" ") }
        chunk += clean
        out += sentences()
        if ownLine { out += flush() }
    }

    /// Splits off every complete sentence: `.!?`, optional closing quotes or
    /// brackets, then a space or the end of the line.
    private mutating func sentences() -> [String] {
        var out: [String] = []
        let chars = chunk
        var start = 0
        var i = scanned
        while i < chars.count {
            if ".!?".contains(chars[i]) {
                var j = i + 1
                while j < chars.count, "\"')]”’".contains(chars[j]) { j += 1 }
                if j == chars.count || chars[j] == " " {
                    let s = String(chars[start..<j]).trimmingCharacters(in: .whitespaces)
                    if Text.speakable(s) { out.append(s) }
                    start = j
                    i = j
                }
            }
            i += 1
        }
        if start > 0 { chunk = Array(chars[start...].drop { $0 == " " }) }
        scanned = chunk.count
        return out
    }

    static func summary(_ f: Fence) -> String {
        f.lang.isEmpty ? "\(f.lines)-line code block" : "\(f.lines)-line \(f.lang) code block"
    }
}
