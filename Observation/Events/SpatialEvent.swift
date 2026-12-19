import AeroSpatialPortableCore

/// Identifiers are shared with Kernel/include/aerospatial_bus.h.
public enum SpatialStream: UInt32, CaseIterable, Codable, SpatialTopicIdentifier {
    case head = 1
    case telemetry = 2
    case video = 3
    case perception = 4
    case diagnostic = 5
}

public typealias SpatialBus = TopicBus<SpatialStream>
public typealias SpatialSubscription = TopicSubscription<SpatialStream>
public typealias SpatialEvent = TopicEvent<SpatialStream>
public typealias RealtimeIngress = TopicIngress<SpatialStream>
