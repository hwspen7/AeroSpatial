import AeroSpatialPortableCore
import Foundation

#if canImport(AeroSpatialObservation) || canImport(AeroSpatialDemo) || canImport(AeroSpatialCore)
#error("optional device and demo modules were built for the core-only host")
#endif

enum HostTopic: UInt32, SpatialTopicIdentifier {
    case range = 1024, velocity = 2048, absent = 4096
}

func check(_ condition: @autoclosure () throws -> Bool, _ message: String) throws {
    guard try condition() else {
        throw NSError(domain: message, code: 1)
    }
}

let range = TopicConfiguration(stream: HostTopic.range, capacity: 1, maximumPayloadBytes: 8,
                               overflow: .rejectNewest)
let velocity = TopicConfiguration(stream: HostTopic.velocity, capacity: 1, maximumPayloadBytes: 8,
                                  overflow: .overwriteOldest)
let bus = try TopicBus(topics: [range, velocity], maxSubscribersPerTopic: 1, payloadBudgetBytes: 16)
guard let subscription = bus.subscribe(.range), let rolling = bus.subscribe(.velocity) else {
    throw NSError(domain: "missing registered subscriptions", code: 1)
}
try check(bus.subscribe(.range) == nil, "subscriber capacity not enforced")
try check(bus.subscribe(.absent) == nil, "unknown topic subscribed")
try check(try subscription.next() == nil, "fresh subscription returned stale data")
let bytes = Data([13, 21])
try check(bus.publish(stream: .range, timestampNanoseconds: 70, clockDomain: 90_001, payload: bytes) == 0,
          "arbitrary clock or topic rejected")
try check(bus.publish(stream: .range, timestampNanoseconds: 71, clockDomain: 90_002, payload: bytes) != 0,
          "changed clock accepted")
try check(bus.publish(stream: .range, timestampNanoseconds: 71, clockDomain: 90_001, payload: bytes) != 0,
          "backpressure not enforced")
try check(bus.publish(stream: .velocity, timestampNanoseconds: 70, clockDomain: 90_002,
                      payload: Data(repeating: 1, count: 9)) != 0, "oversize payload accepted")
try check(bus.publish(stream: .velocity, timestampNanoseconds: 70, clockDomain: 90_002, payload: bytes) == 0,
          "second clock or topic rejected")
try check(bus.publish(stream: .velocity, timestampNanoseconds: 71, clockDomain: 90_002, payload: bytes) == 0,
          "overwrite policy not honored")
try check(try subscription.next()?.payload == bytes, "wrong independent payload")
try check(try rolling.next()?.missed == 1, "overwrite loss not accounted for")
try check(bus.publish(stream: .absent, timestampNanoseconds: 70, clockDomain: 90_003, payload: bytes) != 0,
          "undeclared topic published")
do {
    _ = try TopicBus(topics: [range, range])
    throw NSError(domain: "duplicate topic accepted", code: 1)
} catch SpatialBusError.invalidConfiguration {}
try check(NativeGeometry.quaternion(yaw: 1, pitch: 2, roll: 3) != nil,
          "native spatial core did not link")
print("portable-core: native geometry, two host topics, two host clocks, backpressure, loss, limits")

let manifest = "AeroSpatialGraph 1\nsource 1024 90001 6 3 6 17 1\nnode source relay 1 0 0\n"
let port = NativeTypedGraph.Port(kind: 6, components: 3, unit: 6, frameID: 17, version: 1)
let bindings = [NativeTypedGraph.Binding("relay", version: 1, operation: 1, port: port)]
do {
    _ = try NativeTypedGraph(manifest: manifest, bindings: bindings, registeredClocks: [90_002])
    throw NSError(domain: "undeclared graph clock accepted", code: 1)
} catch is NativeTypedGraph.Failure {}
let graph = try NativeTypedGraph(manifest: manifest, bindings: bindings, registeredClocks: [90_001],
                                 deadlineNS: 1_000_000_000)
let stamp = NativeTypedGraph.Stamp(stream: 1024, domain: 90_001, sequence: 1, source: 100,
                                    mapped: 110, arrival: 120, uncertainty: 1)
try graph.push(stamp, port: port, values: [1, 2, 3])
try check(try graph.read("source")?.values == [1, 2, 3], "host clock graph failed")
print("portable-core: host clock graph")
