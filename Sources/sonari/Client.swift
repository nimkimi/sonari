import Darwin
import Foundation
import SonariCore

/// CLI side: one short HTTP call to the app.
enum Client {
    enum Failure: Error, Equatable {
        case down
        /// Loopback connect refused by a sandbox (EPERM).
        case sandboxed
        /// Connected, but no status line came back in time: the process is there.
        case silent
        case noToken
        case bad(String)
    }

    struct Response {
        let status: Int
        let body: Data
    }

    /// What a call waits for when its caller names no deadline.
    static let defaultTimeout = 3.0

    /// A shadow app's port first, then the real one: a stale marker left by a
    /// killed shadow run must not hide the real app.
    static func ports(_ paths: Paths) -> [Int] {
        (shadowPort(paths).map { [$0] } ?? []) + [Identity.port]
    }

    /// The port a shadow app wrote into its app dir.
    static func shadowPort(_ paths: Paths) -> Int? {
        Files.read(paths.shadowMarker).flatMap { Int(String(decoding: $0, as: UTF8.self)) }
    }

    /// `timeout` bounds each port's whole call (connect, send, reply). `ports` replaces
    /// the default list. `needsToken: false` still probes with no token file: any reply,
    /// a 403 included, shows the app is there.
    static func call(_ paths: Paths, _ method: String, _ path: String, _ body: [String: Any]? = nil,
                     timeout: Double = defaultTimeout, ports only: [Int]? = nil, needsToken: Bool = true) -> Result<Response, Failure> {
        var last = Result<Response, Failure>.failure(.down)
        for port in only ?? ports(paths) {
            last = call(paths, port, method, path, body, timeout: timeout, needsToken: needsToken)
            if case .failure(.down) = last { continue }
            if case .failure(.silent) = last { continue }
            return last
        }
        return last
    }

    static func call(_ paths: Paths, _ port: Int, _ method: String, _ path: String, _ body: [String: Any]?,
                     timeout: Double = defaultTimeout, needsToken: Bool = true) -> Result<Response, Failure> {
        let end = Date().addingTimeInterval(timeout)
        let token = Files.readToken(paths) ?? ""
        if token.isEmpty && needsToken { return .failure(.noToken) }
        let payload = body.flatMap { try? JSONSerialization.data(withJSONObject: $0) } ?? Data()
        var head = "\(method) \(path) HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nX-Sonari-Token: \(token)\r\nConnection: close\r\n"
        if method == "POST" { head += "Content-Type: application/json\r\nContent-Length: \(payload.count)\r\n" }
        let request = Data((head + "\r\n").utf8) + payload

        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return .failure(.bad("socket")) }
        defer { close(fd) }
        // A peer that resets mid-send is a failed call (EPIPE), not a dead process.
        var on: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout<Int32>.size))
        func left() -> Double { max(0.001, end.timeIntervalSinceNow) }
        var addr = sockaddr_in()
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(UInt16(port).bigEndian)
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        // A listener with a full backlog never answers a connect: bound it by the deadline.
        let flags = fcntl(fd, F_GETFL)
        _ = fcntl(fd, F_SETFL, flags | O_NONBLOCK)
        var rc = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        var err = errno
        if rc != 0 && err == EINPROGRESS {
            var p = pollfd(fd: fd, events: Int16(POLLOUT), revents: 0)
            if poll(&p, 1, Int32(left() * 1000)) == 1 {
                var soError: Int32 = 0
                var len = socklen_t(MemoryLayout<Int32>.size)
                getsockopt(fd, SOL_SOCKET, SO_ERROR, &soError, &len)
                (rc, err) = (soError, soError)
            } else {
                err = ETIMEDOUT
            }
        }
        if rc != 0 { return .failure(failure(connectErrno: err)) }
        _ = fcntl(fd, F_SETFL, flags)
        var tv = socketTimeout(left())
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        let sent = request.withUnsafeBytes { Darwin.send(fd, $0.baseAddress, $0.count, 0) }
        guard sent == request.count else { return .failure(.silent) }
        // Each read waits in poll() for what is left of the deadline, so a
        // trickling reply cannot hold the call past it.
        var reply = Data()
        var buf = [UInt8](repeating: 0, count: 65_536)
        var whole = false
        while !whole {
            let ms = Int32((end.timeIntervalSinceNow * 1000).rounded(.up))
            guard ms > 0 else { break }
            var p = pollfd(fd: fd, events: Int16(POLLIN), revents: 0)
            let ready = poll(&p, 1, ms)
            if ready < 0 && errno == EINTR { continue }
            guard ready > 0 else { break }
            let n = recv(fd, &buf, buf.count, 0)
            if n < 0 && errno == EINTR { continue }
            guard n > 0 else { whole = n == 0; break }
            reply.append(contentsOf: buf[0..<n])
            whole = isWhole(reply)
        }
        guard let split = reply.range(of: Data("\r\n\r\n".utf8)),
              let line = String(data: reply[..<split.lowerBound], encoding: .utf8)?.split(separator: " "),
              line.count >= 2, let status = Int(line[1]) else { return .failure(.silent) }
        // A reply the deadline cut is not an answer.
        guard whole else { return .failure(.bad("no whole reply from the app within \(timeout) s")) }
        return .success(Response(status: status, body: reply[split.upperBound...]))
    }

    /// A refused sandbox connect is EPERM; any other failure to connect is the app being down.
    static func failure(connectErrno err: Int32) -> Failure { err == EPERM ? .sandboxed : .down }

    /// The head and as many body bytes as its Content-Length says.
    static func isWhole(_ reply: Data) -> Bool {
        guard let split = reply.range(of: Data("\r\n\r\n".utf8)) else { return false }
        let head = String(decoding: reply[..<split.lowerBound], as: UTF8.self).lowercased()
        guard let field = head.split(separator: "\r\n").first(where: { $0.hasPrefix("content-length:") }),
              let length = Int(field.dropFirst("content-length:".count).trimmingCharacters(in: .whitespaces)) else { return false }
        return reply.count - split.upperBound >= length
    }

    /// A socket timeout for `seconds`: the microseconds stay below one second
    /// (1_000_000 is EINVAL, so no timeout at all), and it is never zero,
    /// which means wait forever.
    static func socketTimeout(_ seconds: Double) -> timeval {
        let s = max(0.001, seconds)
        let whole = s.rounded(.down)
        return timeval(tv_sec: Int(whole), tv_usec: Int32(min(999_999, ((s - whole) * 1_000_000).rounded(.down))))
    }

    static func message(_ f: Failure) -> String {
        switch f {
        case .down: "sonari: the app is not running (start it with: sonari daemon)"
        case .silent: "sonari: the app took the connection but did not answer"
        case .sandboxed: "sonari: a sandbox blocked the connection to 127.0.0.1; run this outside the sandbox"
        case .noToken: "sonari: no token in ~/\(Identity.appDirName); start the app once with: sonari daemon"
        case let .bad(s): "sonari: \(s)"
        }
    }

    static func error(_ body: Data) -> String? {
        (try? JSONSerialization.jsonObject(with: body) as? [String: Any])?["error"] as? String
    }
}
