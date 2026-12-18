import XCTest
import AeroSpatialCore
@testable import AeroSpatial

final class IntegrationTests: XCTestCase {
    func testInstalledApplicationKeepsUsageDescriptions() {
        for key in ["NSMotionUsageDescription", "NSLocationWhenInUseUsageDescription", "DJISDKAppKey"] {
            let value = Bundle.main.object(forInfoDictionaryKey: key) as? String
            XCTAssertFalse(value?.isEmpty ?? true, "Missing installed key \(key)")
        }
    }

    @MainActor func testDisabledOutputStillMonitorsStaleLink() async {
        let model = AppModel()
        model.switchMode(.dji)
        model.aircraft = AircraftSnapshot(uptime: ProcessInfo.processInfo.systemUptime - 5,
            source: .dji, connected: true, flying: true, altitudeMeters: 20)
        model.controlTick()
        XCTAssertEqual(model.latestAdvisory?.code, "telemetry_stale")
        XCTAssertNotNil(model.aircraftStreamQuality)
        XCTAssertNil(model.aircraft.altitudeMeters)
        XCTAssertFalse(model.armed)
    }

    @MainActor func testDisconnectAndStaleDirection() async {
        let model = AppModel()
        model.relativePosition = Geodesy.relativePosition(from: GeoPoint(latitude: 1, longitude: 1),
            to: GeoPoint(latitude: 1.1, longitude: 1), observerHeadingDegrees: 0)
        XCTAssertNotNil(model.relativePosition)
        model.synchronized = true
        model.adapter.disconnect()
        XCTAssertNil(model.relativePosition)
        XCTAssertFalse(model.synchronized)
        model.announceDirection()
        XCTAssertTrue(model.message.contains("GPS"))
    }

    @MainActor func testPersistentWriteRejectionDoesNotReenterStop() async {
        let model = AppModel()
        // Inactive writer rejects every single record, including any terminal record.
        model.recording = true
        model.log("head", source: "test")
        XCTAssertFalse(model.recording)
        model.recording = true
        model.stopRecording()
        XCTAssertFalse(model.recording)
    }
}
