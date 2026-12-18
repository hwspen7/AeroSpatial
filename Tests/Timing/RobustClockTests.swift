import XCTest
@testable import AeroSpatialCore

final class RobustClockTests: XCTestCase {
    func testEstimateWithOutlierAndBoundedExtrapolation() throws {
        var pairs = (0..<32).map { index in
            let source = 10000 + Double(index) * 0.5
            return ClockPair(sourceSeconds: source,
                             hostSeconds: 50 + source * 1.00008 + (index.isMultiple(of: 2) ? 0.0001 : -0.0001))
        }
        pairs[7] = ClockPair(sourceSeconds: pairs[7].sourceSeconds,
                             hostSeconds: pairs[7].hostSeconds + 0.15)
        let result = try XCTUnwrap(RobustClock.fit(pairs))
        XCTAssertEqual(result.rejected, 1)
        XCTAssertLessThan(abs(result.scale - 1.00008), 1e-5)
        let prediction = try XCTUnwrap(result.translate(sourceSeconds: 10005))
        XCTAssertLessThan(abs(prediction.hostSeconds - (50 + 10005 * 1.00008)), 0.003)
        XCTAssertNil(result.translate(sourceSeconds: 10100))
        XCTAssertNotNil(result.translate(sourceSeconds: 10016, maximumExtrapolationSeconds: 1))
    }

    func testInvalidClockIsRejected() {
        XCTAssertNil(RobustClock.fit([ClockPair(sourceSeconds: 1, hostSeconds: 1)]))
        XCTAssertNil(RobustClock.fit((0..<8).map {
            ClockPair(sourceSeconds: Double($0), hostSeconds: Double($0) * 1.5)
        }))
    }
}

extension RobustClockTests {
    func testSlidingFitRefreshesAfterWindowFills() async {
        for window in [5, 47, 48] {
            let registry = OnlineClockRegistry(window: window)
            for i in 1...96 {
                let result = await registry.observe(domain: 1, sourceSeconds: Double(i),
                                                    hostSeconds: 10 + Double(i))
                XCTAssertEqual(result, .accepted)
            }
            let value = await registry.translate(domain: 1, sourceSeconds: 96)
            XCTAssertEqual(Double(value?.alignedNanoseconds ?? 0), 106_000_000_000, accuracy: 2)
            XCTAssertEqual(value?.calibrationRevision, 24)
            let stale = await registry.translate(domain: 1, sourceSeconds: 96.4)
            XCTAssertNil(stale)
            for i in 97...152 {
                let result = await registry.observe(domain: 1, sourceSeconds: Double(i),
                    hostSeconds: 10 + Double(i) + Double(i-96)*0.00005)
                XCTAssertEqual(result, .accepted)
            }
            let drifted = await registry.translate(domain: 1, sourceSeconds: 152)
            XCTAssertEqual(Double(drifted?.alignedNanoseconds ?? 0), 162_002_800_000, accuracy: 100)
            XCTAssertEqual(drifted?.calibrationRevision, 38)
        }
    }
    func testControlPairRejectsSkewAndFutureSamples() {
        var sync = SensorSynchronizer()
        XCTAssertTrue(sync.append(AircraftSnapshot(uptime: 1, source: .dji, connected: true, flying: false)))
        XCTAssertTrue(sync.append(HeadSample(uptime: 1.3, pose: HeadPose(yaw: 0, pitch: 0, roll: 0))))
        XCTAssertNil(sync.paired(at: 1.2))
        XCTAssertNil(sync.paired(at: 1.31))
        XCTAssertTrue(sync.append(AircraftSnapshot(uptime: 1.32, source: .dji, connected: true, flying: false)))
        XCTAssertEqual(sync.paired(at: 1.33)?.head.uptime, 1.3)
        XCTAssertNil(sync.paired(at: 2))
    }
}
