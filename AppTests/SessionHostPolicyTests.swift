import Foundation
import XCTest
@testable import AeroSpatial

final class SessionHostPolicyTests: XCTestCase {
    @MainActor func testDeniedRecordingDoesNotCreateAnActiveSession() throws {
        var denied: [SessionHostPolicy.Action] = []
        let policy = SessionHostPolicy(authorize: { _, _ in false },
                                      audit: { action, allowed in
            if !allowed { denied.append(action) }
        })
        let recorder = SessionRecorder(policy: policy)
        XCTAssertThrowsError(try recorder.start())
        XCTAssertNil(recorder.activeURL)
        XCTAssertEqual(denied, [.write])
    }

    @MainActor func testBackupIsDeniedAndSharingRequiresAnExplicitRequest() throws {
        let folder = FileManager.default.temporaryDirectory
        let policy = SessionHostPolicy.local
        XCTAssertThrowsError(try policy.require(.backup, folder, explicit: true))
        XCTAssertThrowsError(try policy.require(.share, folder, explicit: false))
        XCTAssertNoThrow(try policy.require(.share, folder, explicit: true))
    }
}
