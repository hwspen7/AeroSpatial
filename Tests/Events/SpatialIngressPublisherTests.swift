import Foundation
import XCTest
@testable import AeroSpatialCore

final class SpatialIngressPublisherTests: XCTestCase {
    func testBoundedIngressAndDrain() async throws {
        let bus = try SpatialBus()
        let reader = try XCTUnwrap(bus.subscribe(.head, latest: true))
        let publisher = SpatialIngressPublisher(bus: bus, capacity: 4)
        let first = HeadSample(uptime: 1.0, pose: HeadPose(yaw: 1, pitch: 2, roll: 3))
        XCTAssertTrue(publisher.send(head: first, simulated: true))
        await publisher.finish()
        let metrics = publisher.snapshot()
        XCTAssertEqual(metrics.queued, 1)
        XCTAssertEqual(metrics.published, 1)
        XCTAssertEqual(metrics.nativeRejected, 0)
        let event = try XCTUnwrap(reader.next())
        XCTAssertTrue(event.quality.contains(.simulated))
        XCTAssertFalse(publisher.send(head: first))
        XCTAssertEqual(publisher.snapshot().rejected, 1)
    }
}

extension SpatialIngressPublisherTests {
    func testSourceAndHostClocks() throws {
        let bus = try SpatialBus()
        let h = try XCTUnwrap(bus.subscribe(.head))
        let a = try XCTUnwrap(bus.subscribe(.telemetry))
        XCTAssertTrue(bus.publish(head: HeadSample(uptime: 1, pose: .init(yaw: 0, pitch: 0, roll: 0))))
        XCTAssertTrue(bus.publish(aircraft: .init(uptime: 1, source: .dji, connected: true, flying: false)))
        let motion = try XCTUnwrap(h.next())
        XCTAssertEqual(motion.clockDomain, 1)
        let event = try XCTUnwrap(a.next())
        XCTAssertEqual(event.clockDomain, 2)
        XCTAssertTrue(event.quality.contains(.clockEstimated))
        if let path = ProcessInfo.processInfo.environment["AS_CLOCK_EXPORT"] {
            let records = [motion, event].map {
                SpatialBusEnvelopeExtended($0, alignedNs: 1_000_000_000,
                                           uncertaintyNs: 20_000, calibrationRevision: 7)
            }
            try JSONEncoder().encode(records).write(to: URL(fileURLWithPath: path))
        }
    }
}
