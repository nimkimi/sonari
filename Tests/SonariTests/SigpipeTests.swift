// A peer that resets the connection must cost a failed call, never the process (SIGPIPE).

import Darwin
import Foundation
import Testing
import SonariCore
@testable import sonari

@Suite struct SigpipeTests {
    /// A listener that accepts one connection, reads nothing, then resets it
    /// (SO_LINGER 0) after `after` seconds. Its port.
    static func resettingPeer(after: Double) -> Int {
        let (l, port) = quietListener(backlog: 1)
        DispatchQueue.global().async {
            let c = accept(l, nil, nil)
            Thread.sleep(forTimeInterval: after)
            var lg = linger(l_onoff: 1, l_linger: 0)
            setsockopt(c, SOL_SOCKET, SO_LINGER, &lg, socklen_t(MemoryLayout<linger>.size))
            close(c); close(l)
        }
        return port
    }

    /// A body far larger than the socket buffers keeps `send` writing when the
    /// reset lands, so the write meets a dead socket: EPIPE, a failed call.
    @Test func aPeerThatResetsMidSendIsAFailureNotADeath() {
        let port = Self.resettingPeer(after: 0.3)
        let p = Temp.home()
        try! Files.write(Data("tok".utf8), to: p.token, mode: 0o600)
        let r = Client.call(p, port, "POST", "/say", ["text": String(repeating: "x", count: 8 << 20)], timeout: 3)
        guard case .failure = r else { Issue.record("a reset peer gave \(r)"); return }
    }
}
