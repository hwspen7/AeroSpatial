import Foundation
import XCTest
import AeroSpatialCore
@testable import AeroSpatial

final class EnduranceIntegrationTests: XCTestCase {
    @MainActor func testEnduranceCounterTracksDurableRecorderRowsNotRejectedInputs() async throws {
        let recorder = SessionRecorder()
        XCTAssertEqual(recorder.durableRecords, 0)
        let first = try recorder.start()
        try recorder.write(SessionRecord(uptime: 1, kind: "session_start", source: "app"))
        XCTAssertThrowsError(try recorder.write(SessionRecord(uptime: 0, kind: "session_end", source: "app")))
        try recorder.write(SessionRecord(uptime: 2, kind: "session_end", source: "app"))
        recorder.stop { _ in }
        let firstOutput = try await recorder.waitForFlush()
        XCTAssertEqual(first, firstOutput)
        XCTAssertEqual(recorder.durableRecords, 2)
        XCTAssertEqual(try Data(contentsOf: firstOutput).split(separator: 10).count, 2)
        let second = try recorder.start()
        try recorder.write(SessionRecord(uptime: 3, kind: "session_start", source: "app"))
        recorder.stop { _ in }
        let secondOutput = try await recorder.waitForFlush()
        XCTAssertEqual(second, secondOutput)
        XCTAssertEqual(recorder.durableRecords, 3)
        XCTAssertEqual(try Data(contentsOf: secondOutput).split(separator: 10).count, 1)
    }

    func testInstalledAppContainsEndurancePrivacyManifest() throws {
        let file = try XCTUnwrap(Bundle.main.url(forResource: "PrivacyInfo", withExtension: "xcprivacy"))
        let plist = try PropertyListSerialization.propertyList(from: Data(contentsOf: file), format: nil)
        let document = try XCTUnwrap(plist as? [String: Any])
        let permissions = try XCTUnwrap(document["NSPrivacyAccessedAPITypes"] as? [[String: Any]])
        let diskSpace = permissions.first { ($0["NSPrivacyAccessedAPIType"] as? String) ==
            "NSPrivacyAccessedAPICategoryDiskSpace" }
        let reasons = try XCTUnwrap(diskSpace?["NSPrivacyAccessedAPITypeReasons"] as? [String])
        XCTAssertEqual(Set(reasons), ["85F4.1", "E174.1"])
    }
}
