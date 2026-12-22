import AeroSpatialPortableCore

/// Estimates only temporal stream quality. It cannot certify sensor accuracy.
public struct SensorHealthMonitor: Sendable {
    public var headGapThreshold = 0.25
    public var telemetryGapThreshold = 1.0
    public var headStaleAfter = 0.40
    public var telemetryStaleAfter = 2.0
    private var head = MonotonicStreamMonitor()
    private var telemetry = MonotonicStreamMonitor()

    public init() {}

    public mutating func reset() {
        head = MonotonicStreamMonitor()
        telemetry = MonotonicStreamMonitor()
    }

    @discardableResult
    public mutating func observeHead(_ sample: HeadSample, receivedAt now: Double) -> SampleVerdict {
        head.observe(timestamp: sample.uptime, now: now, valid: sample.pose.isFinite,
                     gapThreshold: headGapThreshold)
    }

    @discardableResult
    public mutating func observeAircraft(_ sample: AircraftSnapshot,
                                         receivedAt now: Double) -> SampleVerdict {
        telemetry.observe(timestamp: sample.uptime, now: now, valid: sample.isValid,
                          gapThreshold: telemetryGapThreshold)
    }

    public func health(at now: Double) -> (head: StreamStatistics, aircraft: StreamStatistics) {
        (head.snapshot(now: now, staleAfter: headStaleAfter),
         telemetry.snapshot(now: now, staleAfter: telemetryStaleAfter))
    }
}
