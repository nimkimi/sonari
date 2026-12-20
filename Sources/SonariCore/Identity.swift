/// The names Sonari lives under on a machine; nothing else hard-codes them.
public enum Identity {
    public static let version = "1.0.0"
    public static let appDirName = ".sonari"
    public static let logName = "sonari.log"
    public static let launchAgentLabel = "com.sonari"
    public static let cliName = "sonari"
    public static let port = 47780
}

/// Paths resolved from `$HOME`, never `NSHomeDirectory()`, so a sacrificial
/// HOME isolates every file.
public struct Paths: Sendable, Equatable {
    public let home: String

    public init(home: String) { self.home = home }

    public var appDir: String { home + "/" + Identity.appDirName }
    public var binary: String { appDir + "/bin/sonari" }
    public var config: String { appDir + "/config.json" }
    public var token: String { appDir + "/token" }
    public var exitNote: String { appDir + "/exit-note.json" }
    public var deadmanStamp: String { appDir + "/deadman.stamp" }
    /// The stamp that throttles `line`.
    public func deadmanStamp(_ line: String) -> String { appDir + "/" + Ping.stampFile(line) }
    public var startupStamp: String { appDir + "/startup.stamp" }
    public var bindFailStamp: String { appDir + "/bindfail.stamp" }
    /// Present only while a `--shadow` app runs; holds its port.
    public var shadowMarker: String { appDir + "/shadow" }
    public var log: String { home + "/Library/Logs/" + Identity.logName }
    /// Present while the app runs; found at start, it means the last run crashed.
    public var runMarker: String { appDir + "/running" }
    /// The crash-detection files of a run. A `--shadow` app keeps its own, so one beside a
    /// real app in the same HOME never takes the real marker for a crash, nor
    /// writes or clears the real note and marker.
    public func crashFiles(shadow: Bool) -> CrashFiles {
        shadow ? CrashFiles(runMarker: runMarker + ".shadow", exitNote: appDir + "/exit-note.shadow.json")
            : CrashFiles(runMarker: runMarker, exitNote: exitNote)
    }
    public var binDir: String { appDir + "/bin" }
    public var launchAgents: String { home + "/Library/LaunchAgents" }
    public var plist: String { launchAgents + "/" + Identity.launchAgentLabel + ".plist" }
    public var localBin: String { home + "/.local/bin" }
    /// The CLI on PATH.
    public var cliLink: String { localBin + "/" + Identity.cliName }
}

public struct CrashFiles: Sendable, Equatable {
    public let runMarker: String
    public let exitNote: String

    public init(runMarker: String, exitNote: String) {
        self.runMarker = runMarker
        self.exitNote = exitNote
    }
}
