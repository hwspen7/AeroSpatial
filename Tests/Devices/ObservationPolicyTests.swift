import Foundation
import XCTest
@testable import AeroSpatialCore

final class ObservationPolicyTests: XCTestCase {
    func testIndependentExpiry() {
        var a = AircraftSnapshot(uptime: 10, source: .dji, connected: true, flying: false,
            position: GeoPoint(latitude: 1, longitude: 2), gimbalPitchDegrees: -1, batteryPercent: 20)
        a.gimbalUptime = 9.5
        a.batteryUptime = 9
        a.expireMeasurements(at: 10)
        XCTAssertEqual(a.gimbalPitchDegrees, -1)
        a.expireMeasurements(at: 10.01)
        XCTAssertNil(a.gimbalPitchDegrees)
        XCTAssertEqual(a.batteryPercent, 20)
        a.expireMeasurements(at: 11.1)
        XCTAssertNil(a.batteryPercent)
        XCTAssertNotNil(a.position)
        a.connected = false
        a.expireMeasurements(at: 11.1)
        XCTAssertNil(a.position)
    }

    func testFusedKinematicsAreOptionalAndExpireAtTheirOwnCallback() throws {
        let legacy = Data(#"{"uptime":10,"source":"dji","connected":true,"flying":false}"#.utf8)
        var sample = try JSONDecoder().decode(AircraftSnapshot.self, from: legacy)
        XCTAssertNil(sample.velocityENU)
        XCTAssertNil(sample.aircraftAttitudeDegrees)
        XCTAssertNil(sample.gimbalAttitudeDegrees)
        sample.velocityENU = AircraftVelocity(north: 2, east: 3, down: 4)
        sample.aircraftAttitudeDegrees = HeadPose(yaw: 3, pitch: 4, roll: 5)
        sample.gimbalAttitudeDegrees = HeadPose(yaw: 6, pitch: 7, roll: 8)
        sample.gimbalUptime = 9.5
        XCTAssertEqual(sample.velocityENU?.east, 3)
        XCTAssertEqual(sample.velocityENU?.north, 2)
        XCTAssertEqual(sample.velocityENU?.up, -4)
        XCTAssertEqual(try JSONDecoder().decode(AircraftSnapshot.self,
            from: JSONEncoder().encode(sample)), sample)
        sample.expireMeasurements(at: 10.01)
        XCTAssertNil(sample.gimbalAttitudeDegrees)
        XCTAssertNotNil(sample.aircraftAttitudeDegrees)
        XCTAssertNotNil(sample.velocityENU)
        sample.connected = false
        sample.expireMeasurements(at: 10.01)
        XCTAssertNil(sample.aircraftAttitudeDegrees)
        XCTAssertNil(sample.velocityENU)
        sample.velocityENU = AircraftVelocity(north: .infinity, east: 3, down: 4)
        XCTAssertFalse(sample.isValid)
    }

    func testBenchRevocationAndClockBounds() throws {
        let session = UUID(), model = "Mavic Air 2"
        let check = try XCTUnwrap(BenchReview(session: session, model: model, firmware: "1.2",
            observedAt: 10, propellersRemoved: true, controllerReady: true, pitchVerified: true))
        XCTAssertTrue(check.permits(session: session, model: model, firmware: "1.2", now: 11))
        XCTAssertFalse(check.permits(session: UUID(), model: model, firmware: "1.2", now: 11))
        XCTAssertFalse(check.permits(session: session, model: model, firmware: "1.3", now: 11))
        XCTAssertFalse(check.permits(session: session, model: model, firmware: "1.2", now: 71))
        XCTAssertFalse(ObservationPolicy.fresh(.nan, at: 1))
        let wall = Date()
        XCTAssertNil(ObservationPolicy.hostTime(measured: wall.addingTimeInterval(-3), wall: wall, uptime: 4))
        XCTAssertEqual(ObservationPolicy.hostTime(measured: wall.addingTimeInterval(-1), wall: wall, uptime: 4), 3)
    }

    func testOverflowBlocksDeliveryUntilReset() throws {
        let batch = CallbackBatch<Int>(capacity: 2)
        let ticket = try XCTUnwrap(batch.offer(1))
        XCTAssertNil(batch.offer(2))
        XCTAssertNil(batch.offer(3))
        XCTAssertFalse(batch.healthy)
        XCTAssertNil(batch.drain(ticket))
        XCTAssertEqual(batch.lossCount, 3)
        batch.reset()
        let next = try XCTUnwrap(batch.offer(4))
        XCTAssertNil(batch.offer(5))
        XCTAssertEqual(batch.drain(ticket), [])
        XCTAssertEqual(batch.drain(next), [4, 5])
    }

    func testBoundedDeliveryAndOldSession() {
        let delivery = LatestDelivery<Int>()
        let first = delivery.reset()
        XCTAssertTrue(delivery.offer(1, generation: first))
        XCTAssertFalse(delivery.offer(2, generation: first))
        XCTAssertEqual(delivery.take(generation: first), 2)
        XCTAssertEqual(delivery.overwritten, 1)
        let next = delivery.reset()
        XCTAssertFalse(delivery.offer(3, generation: first))
        XCTAssertTrue(delivery.offer(4, generation: next))
        XCTAssertNil(delivery.take(generation: first))
        XCTAssertEqual(delivery.take(generation: next), 4)
    }
}
