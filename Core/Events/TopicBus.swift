import AeroSpatialNative
import Foundation

/// Host topic identifiers are nonzero numeric identifiers on the wire.
public protocol SpatialTopicIdentifier: Hashable, Sendable, RawRepresentable where RawValue == UInt32 {}

public enum TopicOverflow: Sendable {
    case overwriteOldest, rejectNewest
    fileprivate var nativeCode: UInt32 {
        switch self {
        case .overwriteOldest: return UInt32(ASBUS_OVERWRITE_OLDEST.rawValue)
        case .rejectNewest: return UInt32(ASBUS_REJECT_NEWEST.rawValue)
        }
    }
}

public struct TopicConfiguration<Stream: SpatialTopicIdentifier>: Sendable {
    public let stream: Stream
    public let capacity: UInt32
    public let maximumPayloadBytes: UInt32
    public let overflow: TopicOverflow

    public init(stream: Stream, capacity: UInt32, maximumPayloadBytes: UInt32, overflow: TopicOverflow) {
        self.stream = stream
        self.capacity = capacity
        self.maximumPayloadBytes = maximumPayloadBytes
        self.overflow = overflow
    }
}

/// Thread-safe in-process topic transport.
public final class TopicBus<Stream: SpatialTopicIdentifier>: @unchecked Sendable {
    private let native: OpaquePointer
    private let publishers: [Stream: OpaquePointer]

    public init(topics: [TopicConfiguration<Stream>], maxSubscribersPerTopic: UInt32 = 16,
                payloadBudgetBytes: UInt64 = 64 * 1024 * 1024,
                sharedBudget: NativeResourceBudget? = nil) throws {
        guard (1...64).contains(topics.count),
              Set(topics.map { $0.stream.rawValue }).count == topics.count else {
            throw SpatialBusError.invalidConfiguration
        }
        var configuration = ASBusConfig(max_topics: UInt32(topics.count),
                                        max_subscribers_per_topic: maxSubscribersPerTopic)
        let bus: OpaquePointer?
        if let sharedBudget {
            bus = as_bus_create_budgeted(&configuration, sharedBudget.handle)
        } else {
            bus = as_bus_create(&configuration)
        }
        guard let created = bus else {
            throw SpatialBusError.invalidConfiguration
        }
        var handles: [Stream: OpaquePointer] = [:]
        guard as_bus_set_payload_budget(created, payloadBudgetBytes) == ASBUS_OK else {
            as_bus_destroy(created)
            throw SpatialBusError.invalidConfiguration
        }
        for topic in topics {
            let stream = topic.stream
            let options = ASBusTopicConfig(stream_id: stream.rawValue, capacity: topic.capacity,
                                           max_payload_bytes: topic.maximumPayloadBytes,
                                           overflow: topic.overflow.nativeCode)
            guard as_bus_add_topic(created, options) == ASBUS_OK,
                  let publisher = as_bus_open_publisher(created, stream.rawValue) else {
                for handle in handles.values { as_bus_close_publisher(handle) }
                as_bus_destroy(created)
                throw SpatialBusError.invalidConfiguration
            }
            handles[stream] = publisher
        }
        native = created
        publishers = handles
    }

    deinit {
        for handle in publishers.values { as_bus_close_publisher(handle) }
        as_bus_destroy(native)
    }

    /// Uses cached native topic handles; does not re-lock the global topic index.
    @discardableResult
    public func publish(stream: Stream, timestampNanoseconds: UInt64,
                        clockDomain: UInt32, kind: UInt32 = 0,
                        quality: SpatialQuality = [.valid], traceID: UInt64 = 0,
                        payload: Data) -> UInt32 {
        guard let publisher = publishers[stream] else { return UInt32(ASBUS_INVALID.rawValue) }
        let header = ASBusHeader(timestamp_ns: timestampNanoseconds, sequence: 0,
                                 trace_id: traceID, stream_id: stream.rawValue,
                                 clock_domain: clockDomain, quality_flags: quality.rawValue, kind: kind)
        let status = payload.withUnsafeBytes { bytes in
            as_bus_publish_fast(publisher, header, bytes.baseAddress, bytes.count)
        }
        return status.rawValue
    }

    public func subscribe(_ stream: Stream, latest: Bool = true) -> TopicSubscription<Stream>? {
        guard let handle = as_bus_subscribe(native, stream.rawValue, latest ? 1 : 0) else { return nil }
        return TopicSubscription(bus: self, stream: stream, handle: handle)
    }

    public func stats(for stream: Stream) -> SpatialStreamStats? {
        var stats = ASBusTopicStats()
        guard as_bus_stats(native, stream.rawValue, &stats) == ASBUS_OK else { return nil }
        return SpatialStreamStats(published: stats.published, overwritten: stats.overwritten,
                                  rejected: stats.rejected, invalid: stats.invalid,
                                  retainedBytes: stats.retained_bytes,
                                  highWaterBytes: stats.high_water_bytes,
                                  retainedEvents: stats.retained_events,
                                  subscribers: stats.active_subscribers,
                                  budgetRejected: stats.budget_rejected)
    }

    public func memoryStats() -> SpatialMemoryStats? {
        var result = ASBusMemoryStats()
        guard as_bus_memory_stats(native, &result) == ASBUS_OK else { return nil }
        return SpatialMemoryStats(limitBytes: result.limit_bytes, liveBytes: result.live_bytes,
                                  highWaterBytes: result.high_water_bytes)
    }
}

/// A leased event is copied into Swift Data before releasing native storage.
public final class TopicSubscription<Stream: SpatialTopicIdentifier>: @unchecked Sendable {
    private let bus: TopicBus<Stream>
    private let stream: Stream
    private let handle: OpaquePointer

    fileprivate init(bus: TopicBus<Stream>, stream: Stream, handle: OpaquePointer) {
        self.bus = bus
        self.stream = stream
        self.handle = handle
    }

    deinit { as_bus_unsubscribe(handle) }

    public func next() throws -> TopicEvent<Stream>? {
        var lease: OpaquePointer?
        var missed: UInt64 = 0
        let status = as_bus_acquire(handle, &lease, &missed)
        if status == ASBUS_EMPTY || status == ASBUS_CLOSED { return nil }
        guard status == ASBUS_OK, let lease else {
            throw SpatialBusError.nativeStatus(status.rawValue)
        }
        defer { as_bus_release(lease) }
        var size = 0
        var header = ASBusHeader()
        let pointer = as_bus_lease_data(lease, &size, &header)
        let payload = pointer.map { Data(bytes: $0, count: size) } ?? Data()
        return TopicEvent(stream: stream, timestampNanoseconds: header.timestamp_ns,
                            sequence: header.sequence, clockDomain: header.clock_domain,
                            traceID: header.trace_id, kind: header.kind,
                            quality: SpatialQuality(rawValue: header.quality_flags),
                            missed: missed, payload: payload)
    }
}
