import AeroSpatialPortableCore
import AeroSpatialNative
import Foundation

/// IDs match the native runtime. Label the timestamp carried by the
/// envelope, not the hardware that produced a host-stamped event.
public enum SensorClock {
    public static let headphones = UInt32(AS_CLOCK_AIRPODS)
    public static let host = UInt32(AS_CLOCK_IPHONE)
    public static let aircraft = UInt32(AS_CLOCK_AIRCRAFT)
}

public extension TopicBus where Stream == SpatialStream {
    /// The formerly implicit demonstration topology is now an explicit adapter preset.
    convenience init(payloadBudgetBytes: UInt64 = 64 * 1024 * 1024,
                     sharedBudget: NativeResourceBudget? = nil) throws {
        try self.init(topics: [
            TopicConfiguration(stream: .head, capacity: 256, maximumPayloadBytes: 512, overflow: .overwriteOldest),
            TopicConfiguration(stream: .telemetry, capacity: 256, maximumPayloadBytes: 4096, overflow: .overwriteOldest),
            TopicConfiguration(stream: .video, capacity: 8, maximumPayloadBytes: 2 * 1024 * 1024, overflow: .overwriteOldest),
            TopicConfiguration(stream: .perception, capacity: 128, maximumPayloadBytes: 8192, overflow: .overwriteOldest),
            TopicConfiguration(stream: .diagnostic, capacity: 128, maximumPayloadBytes: 4096, overflow: .rejectNewest)
        ], payloadBudgetBytes: payloadBudgetBytes, sharedBudget: sharedBudget)
    }

    /// Historical callers without an explicit clock use the observation host clock.
    @discardableResult
    func publish(stream: SpatialStream, timestampNanoseconds: UInt64,
                 kind: UInt32 = 0, quality: SpatialQuality = [.valid], traceID: UInt64 = 0,
                 payload: Data) -> UInt32 {
        publish(stream: stream, timestampNanoseconds: timestampNanoseconds,
                clockDomain: SensorClock.host, kind: kind, quality: quality,
                traceID: traceID, payload: payload)
    }
}
