import Foundation

/// Hand-written HTTP/1.1 for one loopback endpoint. Pure: bytes in,
/// verdicts out; the listener owns sockets and deadlines.
public enum HTTP {
    public static let headCap = 16 * 1024
    public static let bodyCap = 8 * 1024 * 1024

    public struct Header: Sendable, Equatable {
        /// Lowercased.
        public let name: String
        public let value: String
    }

    public struct Head: Sendable, Equatable {
        public let method: String
        public let path: String
        /// In arrival order.
        public let headers: [Header]

        public func values(_ name: String) -> [String] {
            headers.filter { $0.name == name }.map(\.value)
        }

        public func value(_ name: String) -> String? { values(name).first }
    }

    public enum Parse: Sendable, Equatable {
        case incomplete
        case tooLarge
        case malformed
        /// `bodyStart`: offset of the first body byte in the buffer.
        case complete(Head, bodyStart: Int)
    }

    static let crlfcrlf: [UInt8] = [13, 10, 13, 10]

    public static func parseHead(_ buf: [UInt8]) -> Parse {
        guard let end = buf.prefix(headCap).firstRange(of: crlfcrlf)?.lowerBound else {
            return buf.count >= headCap ? .tooLarge : .incomplete
        }
        guard let text = String(bytes: buf[0..<end], encoding: .utf8) else { return .malformed }
        var lines = text.components(separatedBy: "\r\n")
        let request = lines.removeFirst().split(separator: " ", omittingEmptySubsequences: false)
        guard request.count == 3, request[2] == "HTTP/1.1" || request[2] == "HTTP/1.0",
              !request[0].isEmpty, request[1].hasPrefix("/") else { return .malformed }
        var headers: [Header] = []
        for line in lines {
            guard let colon = line.firstIndex(of: ":"), colon != line.startIndex,
                  !line.first!.isWhitespace else { return .malformed }
            let name = line[..<colon].lowercased()
            guard !name.contains(where: \.isWhitespace) else { return .malformed }
            headers.append(Header(name: name, value: line[line.index(after: colon)...].trimmingCharacters(in: .whitespaces)))
        }
        return .complete(Head(method: String(request[0]), path: String(request[1]), headers: headers),
                         bodyStart: end + 4)
    }

    public enum Verdict: Sendable, Equatable {
        /// 403, then close. The body is never read.
        case reject(status: Int, reason: String)
        /// Authenticated. Read `length` body bytes; `drain` means read and discard.
        case accept(length: Int, drain: Bool)
    }

    /// Header checks before any body byte. Token first, so nothing about
    /// the request is answered differently to an unauthenticated caller.
    public static func validate(_ head: Head, token: [UInt8], port: Int) -> Verdict {
        let tokens = head.values("x-sonari-token")
        guard tokens.count == 1, constantTimeEqual(Array(tokens[0].utf8), token) else {
            return .reject(status: 403, reason: "token")
        }
        guard head.values("host") == ["127.0.0.1:\(port)"] else { return .reject(status: 403, reason: "host") }
        guard head.value("origin") == nil else { return .reject(status: 403, reason: "origin") }
        guard head.method == "GET" || head.method == "POST" else { return .reject(status: 403, reason: "method") }
        guard head.value("transfer-encoding") == nil else { return .reject(status: 411, reason: "chunked") }
        let lengths = head.values("content-length")
        guard lengths.count <= 1 else { return .reject(status: 403, reason: "length") }
        if head.method == "GET" {
            guard lengths.isEmpty || lengths == ["0"] else { return .reject(status: 403, reason: "length") }
            return .accept(length: 0, drain: false)
        }
        guard isJSON(head.value("content-type")) else { return .reject(status: 403, reason: "content-type") }
        guard let raw = lengths.first else { return .reject(status: 411, reason: "length") }
        guard !raw.isEmpty, raw.allSatisfy(\.isASCII), raw.allSatisfy(\.isNumber), raw.count <= 12,
              let n = Int(raw) else { return .reject(status: 403, reason: "length") }
        return .accept(length: n, drain: n > bodyCap)
    }

    static func isJSON(_ value: String?) -> Bool {
        guard let value else { return false }
        let type = value.split(separator: ";", maxSplits: 1)[0].trimmingCharacters(in: .whitespaces).lowercased()
        return type == "application/json"
    }

    /// Time depends on the length of `expected` only.
    public static func constantTimeEqual(_ given: [UInt8], _ expected: [UInt8]) -> Bool {
        guard !expected.isEmpty else { return false }
        var diff = UInt8(given.count == expected.count ? 0 : 1)
        for i in 0..<expected.count {
            diff |= expected[i] ^ (i < given.count ? given[i] : 0)
        }
        return diff == 0
    }

    public enum Route: Sendable, Equatable {
        case claude, say, health
        case ctl(String)
    }

    public static func route(_ head: Head) -> Route? {
        switch (head.method, head.path) {
        case ("POST", "/claude"): return .claude
        case ("POST", "/say"): return .say
        case ("GET", "/health"): return .health
        case ("POST", let p) where p.hasPrefix("/ctl/") && p.count > 5:
            return .ctl(String(p.dropFirst(5)))
        default: return nil
        }
    }

    public static func response(_ status: Int, _ body: [UInt8] = []) -> [UInt8] {
        let reason = [200: "OK", 204: "No Content", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                      411: "Length Required", 500: "Internal Server Error", 503: "Service Unavailable"][status] ?? "Status"
        var head = "HTTP/1.1 \(status) \(reason)\r\nContent-Length: \(body.count)\r\nConnection: close\r\n"
        if !body.isEmpty { head += "Content-Type: application/json\r\n" }
        return Array((head + "\r\n").utf8) + body
    }
}
