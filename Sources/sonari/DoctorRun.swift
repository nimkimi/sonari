import Foundation
import SonariCore

/// Gathers what `sonari doctor` measures; the core judges it. Read-only.
enum DoctorRun {
    /// Sonari 0.x's agents, by label. Only ever asked about.
    static let oldLabels = ["com.sonari.speechd", "com.sonari.hotkeyd"]

    /// Claude Code's sandbox sets `SANDBOX_RUNTIME`; a refused loopback
    /// connect is the other sign.
    static func sandboxed(env: [String: String], failure: Client.Failure?) -> Bool {
        env["SANDBOX_RUNTIME"] != nil || failure == .sandboxed
    }

    /// The login session's token is asked about only for the account's own HOME:
    /// a sacrificial HOME's token file is not the one the session holds.
    static func facts(paths: Paths, status: StatusReport?, sandboxed: Bool, realHome: Bool, launchctl: Launchctl, uid: Int) -> DoctorFacts {
        DoctorFacts(
            status: status,
            settings: Files.read(paths.home + "/.claude/settings.json"),
            // launchctl sees nothing from inside the sandbox.
            oldSonariLoaded: !sandboxed && oldLabels.contains { launchctl.loaded("gui/\(uid)/\($0)") },
            sandboxed: sandboxed,
            appToken: sandboxed || !realHome ? nil : (launchctl.getenv("SONARI_TOKEN"), Files.readToken(paths)))
    }

    /// The report for the terminal: the rows, then the verdict.
    static func report(_ facts: DoctorFacts) -> String {
        Doctor.text(facts) + "\n\n" + Doctor.verdict(facts)
    }
}
