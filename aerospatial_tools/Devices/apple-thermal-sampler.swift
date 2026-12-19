import Foundation
import Dispatch

#if os(macOS) && arch(arm64)
func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 3,
      let seconds=Double(CommandLine.arguments[1]),
      let interval=Double(CommandLine.arguments[2]),
      seconds.isFinite, interval.isFinite,
      seconds >= 1, seconds <= 86400, interval >= 0.2, interval <= 30,
      interval <= seconds, seconds / interval <= 100000 else {
    fail("Invalid thermal sampling parameters.")
}
let start=DispatchTime.now().uptimeNanoseconds
let duration=UInt64(seconds * 1_000_000_000)
var count=0
while true {
    let now=DispatchTime.now().uptimeNanoseconds
    let state: String
    switch ProcessInfo.processInfo.thermalState {
    case .nominal: state="nominal"
    case .fair: state="fair"
    case .serious: state="serious"
    case .critical: state="critical"
    @unknown default: fail("Unrecognized Foundation system thermal state.")
    }
    let row=["monotonic_ns":String(now),"state":state]
    do {
        let data=try JSONSerialization.data(withJSONObject:row,options:[.sortedKeys])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data([10]))
    } catch {
        fail("Unable to encode Foundation thermal observation.")
    }
    count += 1
    if state == "critical" || state == "serious" || now-start >= duration { break }
    guard count < 100002 else { fail("System thermal sample budget exceeded.") }
    Thread.sleep(forTimeInterval:interval)
}
#else
FileHandle.standardError.write(Data("Thermal capture requires physical Apple Silicon macOS.\n".utf8))
exit(2)
#endif
