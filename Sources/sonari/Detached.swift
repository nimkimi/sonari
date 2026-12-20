import Darwin
import Foundation
import SonariCore

/// Sound that outlives the process: the dead-man hook returns at
/// once, and the hang watchdog aborts, so nothing here plays in-process.
enum Detached {
    /// Fire and forget. The child gets its own session and `/dev/null` for
    /// stdin, stdout and stderr, so a hook never waits on a pipe it holds.
    @discardableResult
    static func spawn(_ path: String, _ args: [String]) -> Bool {
        var actions: posix_spawn_file_actions_t?
        posix_spawn_file_actions_init(&actions)
        defer { posix_spawn_file_actions_destroy(&actions) }
        for fd in Int32(0)...2 { posix_spawn_file_actions_addopen(&actions, fd, "/dev/null", fd == 0 ? O_RDONLY : O_WRONLY, 0) }
        var attr: posix_spawnattr_t?
        posix_spawnattr_init(&attr)
        defer { posix_spawnattr_destroy(&attr) }
        posix_spawnattr_setflags(&attr, Int16(POSIX_SPAWN_SETSID))
        let argv = ([path] + args).map { strdup($0) } + [nil]
        defer { argv.forEach { free($0) } }
        var pid: pid_t = 0
        return posix_spawn(&pid, path, &actions, &attr, argv, environ) == 0
    }

    /// The failure earcon, then `line` in the configured voice (one voice).
    static func alarm(_ line: String, config: Config) {
        spawn("/bin/sh", alarmArgs(line, config: config))
    }

    /// `sh -c` plays the sound if its file exists, then says the line in the
    /// configured voice. A name only the app's resolver knows ("Ava (Premium)")
    /// makes `say -v` exit "Voice not found", so the line falls back to the
    /// default voice rather than going unsaid for the throttle's 10 minutes.
    static func alarmArgs(_ line: String, config: Config, say: String = "/usr/bin/say", afplay: String = "/usr/bin/afplay") -> [String] {
        ["-c", "[ -f \"$1\" ] && \"$5\" \"$1\"; [ -n \"$3\" ] && \"$2\" -v \"$3\" -- \"$4\" || exec \"$2\" -- \"$4\"",
         "sh", failureSound(config), say, config.voice ?? "", line, afplay]
    }

    /// The failure earcon alone, for a process that is about to abort.
    static func failureOnly(config: Config) {
        spawn("/bin/sh", ["-c", "[ -f \"$1\" ] && exec /usr/bin/afplay \"$1\"", "sh", failureSound(config)])
    }

    /// The configured failure earcon's file; empty when it names no system sound.
    static func failureSound(_ config: Config) -> String {
        let name = config.earcon(.failure)
        return name.isEmpty || name.contains("/") ? "" : "/System/Library/Sounds/\(name).aiff"
    }
}
