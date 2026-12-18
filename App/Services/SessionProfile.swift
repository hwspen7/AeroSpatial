import Darwin
import Foundation

/// Fixed storage. Sampled once per second while the app control loop runs.
/// CPU is process time divided by elapsed time, including all threads.
/// Darwin's ru_maxrss is the process lifetime high water in bytes.
struct SessionProfile {
    private var start: Double?
    private var last: Double?
    private var firstCPU: Double?
    private var latestCPU: Double?
    private var maxGap = 0.0
    private var peakRSS: Int64 = 0
    private var heat = [Int](repeating: 0, count: 4)
    private var failures = 0
    private var paired = 0
    private var gimbal = 0

    mutating func sample(now: Double, pairedFresh: Bool, gimbalFresh: Bool) {
        guard now.isFinite, now >= 0, now - (last ?? (now - 1)) >= 1 else { return }
        var usage = rusage()
        guard getrusage(RUSAGE_SELF, &usage) == 0 else {
            failures += 1
            return
        }
        let seconds = Double(usage.ru_utime.tv_sec) + Double(usage.ru_stime.tv_sec)
        let micros = Double(usage.ru_utime.tv_usec) + Double(usage.ru_stime.tv_usec)
        let cpu = seconds + micros / 1_000_000
        if start == nil { start = now; firstCPU = cpu }
        latestCPU = cpu
        maxGap = max(maxGap, now - (last ?? now))
        last = now
        peakRSS = max(peakRSS, Int64(usage.ru_maxrss))
        let level = ProcessInfo.processInfo.thermalState.rawValue
        if heat.indices.contains(level) { heat[level] += 1 } else { failures += 1 }
        if pairedFresh { paired += 1 }
        if gimbalFresh { gimbal += 1 }
    }

    var report: [String: Any] {
        let span = (last ?? 0) - (start ?? 0)
        var result: [String: Any] = [
            "duration_s": span, "max_sample_gap_s": maxGap,
            "thermal_samples": heat, "sample_errors": failures,
            "process_peak_rss_bytes": peakRSS, "paired_fresh_samples": paired,
            "fresh_gimbal_samples": gimbal
        ]
        if span > 0, let firstCPU, let latestCPU {
            result["mean_cpu_cores"] = (latestCPU - firstCPU) / span
        }
        return result
    }
}
