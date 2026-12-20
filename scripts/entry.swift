// Lane A entry point. `__swiftPMEntryPoint` is toolchain-pinned: if it goes,
// this file stops compiling and test-core.sh fails loudly, by design.
import Testing

@main struct Runner {
    static func main() async { await Testing.__swiftPMEntryPoint() as Never }
}
