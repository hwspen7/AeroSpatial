import Foundation
import AeroSpatialPortableCore
import AeroSpatialDemo

let args = Array(CommandLine.arguments.dropFirst())
let dropout = args.count == 4 ? Int(args[3]) : nil
guard (1...4).contains(args.count),
      let duration = args.count > 1 ? Int(args[1]) : 10,
      let seed = args.count > 2 ? Int(args[2]) : 7,
      args.count < 4 || dropout != nil else {
    fputs("Usage: aerospatial-scenario OUTPUT.jsonl [duration_seconds] [seed] [dropout_start_second]\n", stderr)
    exit(2)
}
do {
    let config = ScenarioSettings(seed: seed, durationSeconds: duration,
                                  headDropoutStart: dropout, headDropoutDuration: dropout == nil ? 0 : 2)
    let records = try ScenarioRunner.generate(config)
    let data = try SessionReplay.encodeJSONL(records)
    try data.write(to: URL(fileURLWithPath: args[0]), options: .atomic)
    print("Generated \(records.count) Swift control-loop records. No hardware was accessed.")
} catch {
    fputs("Scenario failed: \(error)\n", stderr)
    exit(2)
}
