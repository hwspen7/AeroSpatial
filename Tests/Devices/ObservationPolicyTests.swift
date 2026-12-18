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
