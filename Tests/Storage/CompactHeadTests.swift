import Foundation
import XCTest
@testable import AeroSpatialCore

final class CompactHeadTests: XCTestCase {
    func testCompactCodecAndTransport() throws {
        let sample = HeadSample(uptime: 12.25,
                                pose: HeadPose(yaw: 10, pitch: -20, roll: 5))
        let encoded = try XCTUnwrap(CompactHeadCodec.encode(sample))
        XCTAssertEqual(encoded.count, 44)
        XCTAssertEqual(CompactHeadCodec.decode(encoded), sample)
        var corrupted = encoded
        corrupted[16] ^= 1
        XCTAssertNil(CompactHeadCodec.decode(corrupted))
        let bus = try SpatialBus()
        let subscription = try XCTUnwrap(bus.subscribe(.head, latest: false))
        XCTAssertTrue(bus.publishCompact(head: sample))
        let event = try XCTUnwrap(subscription.next())
        XCTAssertEqual(event.kind, CompactHeadCodec.messageKind)
        XCTAssertEqual(CompactHeadCodec.decode(event.payload), sample)
    }
    func testHeadClockAndQualityAgreeAcrossEncodings() throws {
        for (simulated, domain, uptime) in [
            (false, SensorClock.headphones, 12.25),
            (true, SensorClock.host, 16.5)
        ] {
            // The bus pins a topic to one clock domain for its entire lifetime.
            let bus = try SpatialBus()
            let subscription = try XCTUnwrap(bus.subscribe(.head, latest: false))
            let sample = HeadSample(uptime: uptime,
                                    pose: HeadPose(yaw: 10, pitch: -20, roll: 5))
            XCTAssertTrue(bus.publish(head: sample, simulated: simulated))
            XCTAssertTrue(bus.publishCompact(head: sample, simulated: simulated))
            let json = try XCTUnwrap(subscription.next())
            let compact = try XCTUnwrap(subscription.next())
            XCTAssertEqual(json.clockDomain, domain)
            XCTAssertEqual(compact.clockDomain, domain)
            let timestamp = try XCTUnwrap(SpatialBus.uptimeNanoseconds(uptime))
            XCTAssertEqual(json.timestampNanoseconds, timestamp)
            XCTAssertEqual(compact.timestampNanoseconds, timestamp)
            let expectedQuality: SpatialQuality = simulated ? [.valid, .simulated] : [.valid]
            XCTAssertEqual(json.quality, expectedQuality)
            XCTAssertEqual(compact.quality, expectedQuality)
            XCTAssertEqual(json.kind, 0)
            XCTAssertEqual(compact.kind, CompactHeadCodec.messageKind)
            XCTAssertEqual(try JSONDecoder().decode(HeadSample.self, from: json.payload), sample)
            XCTAssertEqual(CompactHeadCodec.decode(compact.payload), sample)
            XCTAssertFalse(bus.publish(head: sample, simulated: !simulated))
            XCTAssertFalse(bus.publishCompact(head: sample, simulated: !simulated))
            XCTAssertNil(try subscription.next())
        }
    }
}
