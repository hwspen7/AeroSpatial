import XCTest
@testable import AeroSpatialCore

final class CueEngineTests: XCTestCase {
    func testDirectionThroughNativeWorkers() throws {
        let engine = try XCTUnwrap(NativeCueEngine())
        let head = HeadPose(yaw: 0, pitch: 0, roll: 0)
        let target = SpatialVector(east: 1, north: 0, up: 1)
        let cue = try XCTUnwrap(engine.step(sequence: 1, mapped: 1, receipt: 2,
                                            uncertainty: 1, head: head, target: target))
        XCTAssertEqual(cue.azimuth, 90, accuracy: 1e-6)
        XCTAssertEqual(cue.elevation, 45, accuracy: 1e-6)
        XCTAssertNil(engine.step(sequence: 1, mapped: 1, receipt: 2,
                                 uncertainty: 1, head: head, target: target))
    }
}
