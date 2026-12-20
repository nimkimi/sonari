import Foundation

/// The top-level members of a JSON object as byte ranges, found in one pass
/// that steps over each value without building it: PostToolUse carries whole
/// tool results (up to 8 MB) and only a few small fields are read.
/// Only the object's own structure is checked; a skipped value's inside is not.
enum JSONMembers {
    typealias Member = (key: Range<Int>, value: Range<Int>)

    /// Key ranges include their quotes. Nil unless `b` is one object.
    static func scan(_ b: UnsafeBufferPointer<UInt8>) -> [Member]? {
        guard let base = b.baseAddress else { return nil }
        let quote = UInt8(ascii: "\""), backslash = UInt8(ascii: "\\")
        var i = 0
        func skipSpace() { while i < b.count, b[i] == 0x20 || b[i] == 0x0A || b[i] == 0x0D || b[i] == 0x09 { i += 1 } }
        func take(_ c: Unicode.Scalar) -> Bool {
            guard i < b.count, b[i] == UInt8(ascii: c) else { return false }
            i += 1
            return true
        }
        /// From an opening quote to just past its closing one; memchr jumps the text.
        func string() -> Bool {
            guard take("\"") else { return false }
            while i < b.count, let p = memchr(base + i, Int32(quote), b.count - i) {
                let end = base.distance(to: p.assumingMemoryBound(to: UInt8.self))
                var k = end - 1
                while k >= i, b[k] == backslash { k -= 1 }
                let escaped = (end - 1 - k) % 2 == 1
                i = end + 1
                if !escaped { return true }
            }
            return false
        }
        func value() -> Bool {
            guard i < b.count else { return false }
            switch b[i] {
            case quote: return string()
            case UInt8(ascii: "{"), UInt8(ascii: "["):
                var depth = 0
                while i < b.count {
                    switch b[i] {
                    case quote: guard string() else { return false }; continue
                    case UInt8(ascii: "{"), UInt8(ascii: "["): depth += 1
                    case UInt8(ascii: "}"), UInt8(ascii: "]"): depth -= 1
                    default: break
                    }
                    i += 1
                    if depth == 0 { return true }
                }
                return false
            default:
                let start = i
                while i < b.count, !",}] \n\r\t".utf8.contains(b[i]) { i += 1 }
                return i > start
            }
        }
        var members: [Member] = []
        skipSpace()
        guard take("{") else { return nil }
        skipSpace()
        if !take("}") {
            repeat {
                skipSpace()
                let k = i
                guard string() else { return nil }
                let key = k..<i
                skipSpace()
                guard take(":") else { return nil }
                skipSpace()
                let v = i
                guard value() else { return nil }
                members.append((key, v..<i))
                skipSpace()
            } while take(",")
            guard take("}") else { return nil }
        }
        skipSpace()
        return i == b.count ? members : nil
    }
}
