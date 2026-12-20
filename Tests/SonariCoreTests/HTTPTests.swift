import Testing
@testable import SonariCore

@Suite struct HTTPTests {
    static let token = Array("t0k3n-abcdefghijklmnopqrstuvwxyz012345".utf8)
    static let port = 47780

    static func raw(_ method: String = "POST", _ path: String = "/say", headers: [String]) -> [UInt8] {
        Array(("\(method) \(path) HTTP/1.1\r\n" + headers.map { $0 + "\r\n" }.joined() + "\r\n").utf8)
    }

    static let good = ["Host: 127.0.0.1:47780", "X-Sonari-Token: t0k3n-abcdefghijklmnopqrstuvwxyz012345",
                       "Content-Type: application/json", "Content-Length: 12"]

    static func verdict(_ method: String = "POST", _ path: String = "/say", headers: [String]) -> HTTP.Verdict? {
        guard case let .complete(head, _) = HTTP.parseHead(raw(method, path, headers: headers)) else { return nil }
        return HTTP.validate(head, token: token, port: port)
    }

    @Test func goodPostIsAccepted() {
        #expect(Self.verdict(headers: Self.good) == .accept(length: 12, drain: false))
    }

    @Test func goodGetIsAccepted() {
        #expect(Self.verdict("GET", "/health", headers: Array(Self.good.prefix(2))) == .accept(length: 0, drain: false))
    }

    @Test func headerNamesAreCaseInsensitive() {
        let h = ["host: 127.0.0.1:47780", "x-sonari-token: t0k3n-abcdefghijklmnopqrstuvwxyz012345",
                 "content-type: Application/JSON; charset=utf-8", "content-length: 3"]
        #expect(Self.verdict(headers: h) == .accept(length: 3, drain: false))
    }

    @Test(arguments: [
        ("missing token", ["Host: 127.0.0.1:47780", "Content-Type: application/json", "Content-Length: 1"], "token"),
        ("wrong token", ["Host: 127.0.0.1:47780", "X-Sonari-Token: t0k3n-abcdefghijklmnopqrstuvwxyz012346",
                         "Content-Type: application/json", "Content-Length: 1"], "token"),
        ("token prefix", ["Host: 127.0.0.1:47780", "X-Sonari-Token: t0k3n", "Content-Type: application/json", "Content-Length: 1"], "token"),
        ("token too long", ["Host: 127.0.0.1:47780", "X-Sonari-Token: t0k3n-abcdefghijklmnopqrstuvwxyz0123456",
                            "Content-Type: application/json", "Content-Length: 1"], "token"),
        ("two tokens", good + ["X-Sonari-Token: t0k3n-abcdefghijklmnopqrstuvwxyz012345"], "token"),
        ("wrong host", ["Host: localhost:47780"] + good.dropFirst(), "host"),
        ("wrong port", ["Host: 127.0.0.1:47781"] + good.dropFirst(), "host"),
        ("no host", Array(good.dropFirst()), "host"),
        ("origin", good + ["Origin: https://evil.example"], "origin"),
        ("null origin", good + ["Origin: null"], "origin"),
        ("text/plain", Array(good.prefix(2)) + ["Content-Type: text/plain", "Content-Length: 1"], "content-type"),
        ("no content type", Array(good.prefix(2)) + ["Content-Length: 1"], "content-type"),
        ("json lookalike", Array(good.prefix(2)) + ["Content-Type: application/jsonp", "Content-Length: 1"], "content-type"),
        ("two lengths", good + ["Content-Length: 12"], "length"),
        ("negative length", Array(good.prefix(3)) + ["Content-Length: -1"], "length"),
        ("hex length", Array(good.prefix(3)) + ["Content-Length: 0x10"], "length"),
    ] as [(String, [String], String)])
    func rejected(_ name: String, _ headers: [String], _ reason: String) {
        #expect(Self.verdict(headers: headers) == .reject(status: 403, reason: reason), "\(name)")
    }

    @Test func otherMethodsRejected() {
        #expect(Self.verdict("OPTIONS", headers: Self.good) == .reject(status: 403, reason: "method"))
        #expect(Self.verdict("PUT", headers: Self.good) == .reject(status: 403, reason: "method"))
    }

    @Test func chunkedNeedsLength() {
        #expect(Self.verdict(headers: Self.good + ["Transfer-Encoding: chunked"]) == .reject(status: 411, reason: "chunked"))
        #expect(Self.verdict(headers: Array(Self.good.prefix(3))) == .reject(status: 411, reason: "length"))
    }

    @Test func getWithBodyRejected() {
        #expect(Self.verdict("GET", "/health", headers: Self.good) == .reject(status: 403, reason: "length"))
    }

    @Test func overCapIsDrained() {
        let h = Array(Self.good.prefix(3)) + ["Content-Length: \(HTTP.bodyCap + 1)"]
        #expect(Self.verdict(headers: h) == .accept(length: HTTP.bodyCap + 1, drain: true))
        let at = Array(Self.good.prefix(3)) + ["Content-Length: \(HTTP.bodyCap)"]
        #expect(Self.verdict(headers: at) == .accept(length: HTTP.bodyCap, drain: false))
    }

    @Test func parseWaitsForBlankLine() {
        let full = Self.raw(headers: Self.good)
        #expect(HTTP.parseHead(Array(full.dropLast(1))) == .incomplete)
        guard case let .complete(head, start) = HTTP.parseHead(full + Array("{\"text\":\"\"}".utf8)) else {
            Issue.record("not complete"); return
        }
        #expect(start == full.count)
        #expect(head.path == "/say" && head.value("content-length") == "12")
    }

    @Test func headCapIsEnforced() {
        let big = Array("POST /say HTTP/1.1\r\nX: ".utf8) + Array(repeating: UInt8(ascii: "a"), count: HTTP.headCap)
        #expect(HTTP.parseHead(big) == .tooLarge)
        let justUnder = Self.raw(headers: ["X: " + String(repeating: "a", count: HTTP.headCap - 40)])
        if justUnder.count <= HTTP.headCap, case .complete = HTTP.parseHead(justUnder) {} else {
            Issue.record("head under the cap should parse (size \(justUnder.count))")
        }
    }

    @Test(arguments: ["GARBAGE\r\n\r\n", "POST /say\r\n\r\n", "POST say HTTP/1.1\r\n\r\n",
                      "POST /say HTTP/2\r\n\r\n", "POST /say HTTP/1.1\r\nNoColon\r\n\r\n",
                      "POST /say HTTP/1.1\r\n folded: x\r\n\r\n", "POST /say HTTP/1.1\r\nBad Name: x\r\n\r\n",
                      "POST /say HTTP/1.1\r\n: empty\r\n\r\n"])
    func malformed(_ text: String) {
        #expect(HTTP.parseHead(Array(text.utf8)) == .malformed)
    }

    @Test func invalidUTF8IsMalformed() {
        #expect(HTTP.parseHead([0xFF, 0xFE] + Array(" / HTTP/1.1\r\n\r\n".utf8)) == .malformed)
    }

    @Test func constantTimeEqual() {
        #expect(HTTP.constantTimeEqual([1, 2, 3], [1, 2, 3]))
        #expect(!HTTP.constantTimeEqual([1, 2], [1, 2, 3]))
        #expect(!HTTP.constantTimeEqual([1, 2, 3, 4], [1, 2, 3]))
        #expect(!HTTP.constantTimeEqual([1, 2, 4], [1, 2, 3]))
        #expect(!HTTP.constantTimeEqual([], []))
        #expect(!HTTP.constantTimeEqual([0, 0, 0], [0, 0, 0, 0]))
    }

    @Test func routes() {
        func r(_ m: String, _ p: String) -> HTTP.Route? {
            guard case let .complete(h, _) = HTTP.parseHead(Self.raw(m, p, headers: [])) else { return nil }
            return HTTP.route(h)
        }
        #expect(r("POST", "/claude") == .claude)
        #expect(r("POST", "/say") == .say)
        #expect(r("GET", "/health") == .health)
        #expect(r("POST", "/ctl/status") == .ctl("status"))
        #expect(r("POST", "/ctl/") == nil)
        #expect(r("GET", "/say") == nil)
        #expect(r("POST", "/health") == nil)
        #expect(r("POST", "/sayx") == nil)
    }

    @Test func responseShape() {
        let empty = String(decoding: HTTP.response(204), as: UTF8.self)
        #expect(empty == "HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        let body = String(decoding: HTTP.response(200, Array("{}".utf8)), as: UTF8.self)
        #expect(body == "HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\nContent-Type: application/json\r\n\r\n{}")
    }
}
