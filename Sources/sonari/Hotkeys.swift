import Carbon.HIToolbox
import SonariCore

/// Global chords through Carbon's `RegisterEventHotKey`: no
/// Accessibility or Input Monitoring permission, and a taken chord is refused
/// rather than shared.
@MainActor
final class Hotkeys {
    /// Hot-key id → verb, for the press handler.
    private(set) var verbs: [UInt32: Verb] = [:]
    /// Controls whose chord is invalid or was refused, by name (status, doctor).
    private(set) var unregistered: [String] = []
    private let onPress: (Verb) -> Void
    /// The press handler is a C callback with no context; there is one `Hotkeys`.
    nonisolated(unsafe) private static var current: Hotkeys?

    init(onPress: @escaping (Verb) -> Void) {
        self.onPress = onPress
        Hotkeys.current = self
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            var id = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &id)
            let n = id.id
            onMain { Hotkeys.current?.press(n) }
            return noErr
        }, 1, &spec, nil, nil)
    }

    func press(_ id: UInt32) {
        if let verb = verbs[id] { onPress(verb) }
    }

    /// Registers each control's chord: the config `keys` entry, else the default.
    /// `only` limits it to the controls the config names (a shadow run must not
    /// take the ⌃⌘ defaults a live Sonari holds). Returns the spoken line for each
    /// chord the system refused.
    func register(keys: [String: String], only: Bool) -> [String] {
        var refused: [String] = []
        for (n, (control, chord)) in Control.chords(keys).enumerated() where !only || keys[control.name] != nil {
            guard let chord else {
                Log.write("hotkey-invalid \(control.name)")
                unregistered.append(control.name)
                continue
            }
            let (code, modifiers) = Hotkeys.carbon(chord)
            var ref: EventHotKeyRef?
            let id = EventHotKeyID(signature: OSType(0x534E_5249), id: UInt32(n))  // 'SNRI'
            let status = RegisterEventHotKey(code, modifiers, id, GetApplicationEventTarget(), 0, &ref)
            Recorder.emit(["sink": "hotkey", "name": control.name, "registered": status == noErr])
            if status == noErr {
                verbs[id.id] = control.verb
            } else {
                Log.write("hotkey-refused \(control.name) \(status)")
                refused.append("Shortcut \(chord.spoken) is taken.")
                unregistered.append(control.name)
            }
        }
        return refused
    }

    /// The Carbon key code and modifier mask of a chord (`Chord.keys` all map).
    nonisolated static func carbon(_ chord: Chord) -> (code: UInt32, modifiers: UInt32) {
        let mask: [Chord.Modifier: Int] = [.ctrl: controlKey, .opt: optionKey, .shift: shiftKey, .cmd: cmdKey]
        return (UInt32(codes[chord.key]!), chord.modifiers.reduce(0) { $0 | UInt32(mask[$1]!) })
    }

    nonisolated private static let codes: [String: Int] = [
        "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E, "f": kVK_ANSI_F,
        "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K, "l": kVK_ANSI_L,
        "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
        "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X,
        "y": kVK_ANSI_Y, "z": kVK_ANSI_Z,
        "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4,
        "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
        "=": kVK_ANSI_Equal, "-": kVK_ANSI_Minus,
        "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6, "f7": kVK_F7,
        "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10, "f11": kVK_F11, "f12": kVK_F12, "f13": kVK_F13,
        "f14": kVK_F14, "f15": kVK_F15, "f16": kVK_F16, "f17": kVK_F17, "f18": kVK_F18, "f19": kVK_F19, "f20": kVK_F20,
        "left": kVK_LeftArrow, "right": kVK_RightArrow, "up": kVK_UpArrow,
    ]
}
