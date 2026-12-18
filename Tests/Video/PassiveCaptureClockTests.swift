import XCTest
@testable import AeroSpatialCore

final class PassiveCaptureClockTests: XCTestCase {
    func testCaptureTicksAreNeverDerivedFromJitteredReceipts() throws {
        var admission = PassiveCaptureClock()
        let first = try admission.consume(captureSeconds: 10.1, receiptNanoseconds: 20_004_000_000)
        let second = try admission.consume(captureSeconds: 10.2, receiptNanoseconds: 20_020_000_000)
        XCTAssertEqual(first.sourceNanoseconds, 10_100_000_000)
        XCTAssertEqual(second.sourceNanoseconds, 10_200_000_000)
        XCTAssertEqual(second.receiptNanoseconds, 20_020_000_000)
        XCTAssertEqual(second.sequence, 2)
        let header = second.header(width: 192, height: 128)
        XCTAssertEqual(header.prefix(8), Data("ASLCLOCK".utf8))
        XCTAssertEqual(header.count, 48)
        XCTAssertEqual(header.suffix(8), Data([128,0,0,0,0,0,0,0]))
    }

    func testReplayInvalidStampAndDiscontinuityDoNotAdvanceSequence() throws {
        var admission = PassiveCaptureClock()
        _ = try admission.consume(captureSeconds: 10.1, receiptNanoseconds: 20_004_000_000)
        for stamp: Double in [10.1,10.09,.infinity,.nan,0,1e19] {
            XCTAssertThrowsError(try admission.consume(captureSeconds: stamp, receiptNanoseconds: 20_009_000_000))
        }
        XCTAssertThrowsError(try admission.consume(captureSeconds: 10.2, receiptNanoseconds: 20_004_000_000))
        XCTAssertEqual(try admission.consume(captureSeconds: 10.2, receiptNanoseconds: 20_010_000_000).sequence, 2)
        admission.interrupt()
        XCTAssertThrowsError(try admission.consume(captureSeconds: 10.3, receiptNanoseconds: 20_020_000_000))
        admission = PassiveCaptureClock()
        XCTAssertEqual(try admission.consume(captureSeconds: 2.5, receiptNanoseconds: 20_030_000_000).sequence, 1)
    }
}
