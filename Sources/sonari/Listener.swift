import Foundation
import Network
import SonariCore

/// Loopback HTTP/1.1. Socket I/O runs on its own queue; only a
/// fully read, authenticated request reaches the app on the main queue.
final class Listener: @unchecked Sendable {
    static let readDeadline = 2.0
    static let unauthenticatedCap = 16

    typealias Handler = @MainActor (HTTP.Head, HTTP.Route?, [UInt8]?) -> (reply: [UInt8], after: () -> Void)

    private let queue = DispatchQueue(label: "sonari.listener")
    private let listener: NWListener
    private let token: [UInt8]
    private let handler: Handler
    private(set) var port: Int
    /// Not yet authenticated, oldest first. Touched on `queue` only.
    private var unauthenticated: [NWConnection] = []
    private var reported = false

    init(port: Int, token: [UInt8], handler: @escaping Handler) throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: UInt16(port))!)
        listener = try NWListener(using: params)
        self.port = port
        self.token = token
        self.handler = handler
    }

    /// `ready` fires once: the bound port, or the error (`.waiting` counts as
    /// failure, since a taken port can surface there).
    func start(ready: @escaping @Sendable (Result<Int, Error>) -> Void) {
        listener.stateUpdateHandler = { [self] state in
            guard !reported else { return }
            switch state {
            case .ready:
                reported = true
                port = Int(listener.port?.rawValue ?? 0)
                ready(.success(port))
            case let .failed(e), let .waiting(e):
                reported = true
                listener.cancel()
                ready(.failure(e))
            default: break
            }
        }
        listener.newConnectionHandler = { [self] c in accept(c) }
        listener.start(queue: queue)
    }

    private func accept(_ c: NWConnection) {
        if unauthenticated.count >= Self.unauthenticatedCap {
            unauthenticated.removeFirst().cancel()
        }
        unauthenticated.append(c)
        c.stateUpdateHandler = { [self] state in
            switch state {
            case .failed, .cancelled: authenticated(c)
            default: break
            }
        }
        let conn = Connection(c, owner: self)
        queue.asyncAfter(deadline: .now() + Self.readDeadline) { conn.expire() }
        c.start(queue: queue)
        conn.readHead()
    }

    /// Leaves the unauthenticated list (authenticated, or gone).
    fileprivate func authenticated(_ c: NWConnection) { unauthenticated.removeAll { $0 === c } }

    fileprivate func verdict(_ head: HTTP.Head) -> HTTP.Verdict {
        HTTP.validate(head, token: token, port: port)
    }

    fileprivate func dispatch(_ conn: Connection, _ head: HTTP.Head, _ body: [UInt8]?) {
        let handler = handler
        let route = HTTP.route(head)
        DispatchQueue.main.async {
            MainActor.assumeIsolated {
                let (reply, after) = handler(head, route, body)
                conn.send(reply)
                after()
            }
        }
    }
}

/// One request per connection (`Connection: close`).
private final class Connection: @unchecked Sendable {
    private let c: NWConnection
    private unowned let owner: Listener
    private var buffer: [UInt8] = []
    private var done = false
    private var want = 0
    private var count = 0
    private var drain = false

    init(_ c: NWConnection, owner: Listener) {
        self.c = c
        self.owner = owner
    }

    /// The deadline covers headers and body; it is moot once dispatched.
    func expire() {
        guard !done else { return }
        done = true
        c.cancel()
    }

    func readHead() {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { [self] data, _, eof, error in
            guard !done else { return }
            if let data { buffer += data }
            switch HTTP.parseHead(buffer) {
            case .incomplete:
                if eof || error != nil { return finish(nil) }
                readHead()
            case .tooLarge, .malformed:
                finish(HTTP.response(400))
            case let .complete(head, bodyStart):
                switch owner.verdict(head) {
                case let .reject(status, reason):
                    Log.write("reject \(reason)")
                    finish(HTTP.response(status))
                case let .accept(length, drain):
                    owner.authenticated(c)
                    self.drain = drain
                    want = length
                    count = buffer.count - bodyStart
                    buffer = drain ? [] : Array(buffer[bodyStart...])
                    if !drain { buffer.reserveCapacity(length) }
                    readBody(head)
                }
            }
        }
    }

    /// `count`: body bytes read so far; `buffer` holds them unless draining.
    private func readBody(_ head: HTTP.Head) {
        if count >= want {
            done = true
            if drain { Log.write("drained \(want)") }
            if buffer.count > want { buffer.removeLast(buffer.count - want) }
            owner.dispatch(self, head, drain ? nil : buffer)
            return
        }
        c.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { [self] data, _, eof, error in
            guard !done else { return }
            guard let data, error == nil else { return finish(nil) }
            count += data.count
            if !drain { buffer += data }
            if eof && count < want { return finish(nil) }
            readBody(head)
        }
    }

    private func finish(_ reply: [UInt8]?) {
        done = true
        guard let reply else { return c.cancel() }
        send(reply)
    }

    func send(_ bytes: [UInt8]) {
        c.send(content: Data(bytes), completion: .contentProcessed { [c] _ in c.cancel() })
    }
}
