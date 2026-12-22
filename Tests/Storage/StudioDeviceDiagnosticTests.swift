import Foundation
import XCTest
@testable import AeroSpatialCore

final class StudioDeviceDiagnosticTests: XCTestCase {
    func testEncodedWireExposesOnlyPassiveDiagnostics() throws {
        let sample = StudioDeviceDiagnostic(stream: "0082428a-c8fe-4f78-82d6-e5663f6e17b5",
             sequence: 4, wallMilliseconds: 1_800_000_000_000, uptimeNanoseconds: 9_007_199_254_740_994,
             source: .deviceAdapter, connected: false, decodedFrames: 27,
             callbackFailures: 3, thermalLevel: 2)
        let line = try sample.wireLine()
        XCTAssertTrue(line.hasPrefix(StudioDeviceDiagnostic.marker))
        let json = Data(line.dropFirst(StudioDeviceDiagnostic.marker.count).utf8)
        let decoded = try XCTUnwrap(JSONSerialization.jsonObject(with: json) as? [String: Any])
        XCTAssertEqual(Set(decoded.keys), ["schema", "stream", "sequence", "observed_unix_ms",
                       "device_uptime_ns", "source", "connected", "decoded_frames", "callback_failures",
                       "thermal_level", "includes_exposure_time", "hardware_attested"])
        XCTAssertEqual(decoded["device_uptime_ns"] as? String, "9007199254740994")
        XCTAssertEqual(decoded["includes_exposure_time"] as? Bool, false)
        XCTAssertEqual(decoded["hardware_attested"] as? Bool, false)
        XCTAssertEqual(decoded["source"] as? String, "device-adapter")
    }
}
