import AeroSpatialCore
import CoreVideo
import XCTest
@testable import AeroSpatial

final class PhoneCaptureClockTests: XCTestCase {
    func testProtectedWriterKeepsCaptureAndReceiptTogetherAndRejectsReceiptOnlyInClockMode() throws {
        let recorder = LumaCapture()
        let path = try recorder.start(withCaptureClock: true)
        defer { try? FileManager.default.removeItem(at: path) }
        var pixels: CVPixelBuffer?
        XCTAssertEqual(CVPixelBufferCreate(nil, 34, 24, kCVPixelFormatType_420YpCbCr8BiPlanarFullRange, nil, &pixels),
                       kCVReturnSuccess)
        let frame = try XCTUnwrap(pixels)
        XCTAssertEqual(CVPixelBufferLockBaseAddress(frame, []), kCVReturnSuccess)
        let base = try XCTUnwrap(CVPixelBufferGetBaseAddressOfPlane(frame, 0))
        let stride = CVPixelBufferGetBytesPerRowOfPlane(frame, 0)
        for y in 0..<24 { memset(base.advanced(by: y * stride), Int32(y), 34) }
        CVPixelBufferUnlockBaseAddress(frame, [])
        var timing = PassiveCaptureClock()
        let observed = try timing.consume(captureSeconds: 2.25, receiptNanoseconds: 8_100_000_000)
        recorder.submit(frame, captureClock: observed)
        recorder.submit(frame, stamp: 9_000_000_000) // DJI-compatible receipt-only path is deliberately refused.
        XCTAssertEqual(recorder.stop(), 1)
        let bytes = try Data(contentsOf: path)
        XCTAssertEqual(bytes.count, 48+34*24)
        XCTAssertEqual(bytes.prefix(48), observed.header(width: 34, height: 24))
        XCTAssertEqual(bytes.suffix(34), Data(repeating: 23,count: 34))
    }
}
