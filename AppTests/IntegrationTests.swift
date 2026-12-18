import XCTest
import CoreMedia
import CoreVideo
import AeroSpatialCore
@testable import AeroSpatial

final class IntegrationTests: XCTestCase {
    func testInferenceQuarantineRequiresExplicitRecovery() {
        var health = InferenceHealth()
        health.record(success: false)
        health.record(success: true)
        health.record(success: false)
        health.record(success: false)
        XCTAssertFalse(health.quarantined)
        health.record(success: false)
        XCTAssertTrue(health.quarantined)
        health.record(success: true)
        XCTAssertTrue(health.quarantined)
        health = InferenceHealth()
        XCTAssertFalse(health.quarantined)
    }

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

    @MainActor func testSimulatorSessionAndStopReset() async throws {
        let model = AppModel()
        model.start()
        model.useDemoHead()
        model.controlTick()
        XCTAssertTrue(model.synchronized)
        model.calibrate()
        XCTAssertTrue(model.calibrated)
        model.arm()
        XCTAssertTrue(model.armed)
        model.startRecording()
        XCTAssertTrue(model.recording)
        model.controlTick()
        model.stop()
        XCTAssertFalse(model.synchronized)
        XCTAssertFalse(model.armed)
        XCTAssertFalse(model.calibrated)
        XCTAssertFalse(model.recording)
        XCTAssertNil(model.head)
        XCTAssertTrue(model.savingRecording)
        model.startRecording()
        XCTAssertFalse(model.recording)
        let exported = try await model.recorder.waitForFlush()
        XCTAssertFalse(model.savingRecording)
        let file = try XCTUnwrap(model.latestSession, model.message)
        XCTAssertEqual(file, exported)
        defer { try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        let flags = try file.deletingLastPathComponent().resourceValues(forKeys: [.isExcludedFromBackupKey])
        XCTAssertEqual(flags.isExcludedFromBackup, true)
        let data = try String(contentsOf: file, encoding: .utf8)
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        let records = try data.split(separator: "\n").map {
            try decoder.decode(SessionRecord.self, from: Data($0.utf8))
        }
        XCTAssertEqual(records.first?.kind, "session_start")
        XCTAssertEqual(records.last?.kind, "session_end")
        XCTAssertEqual(records.compactMap(\.sequence), Array(records.indices))
        XCTAssertTrue(records.contains { $0.kind == "head" })
        XCTAssertTrue(records.contains { $0.kind == "disarm" })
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

    @MainActor func testElevationRequiresSharedDatumAndStationaryFreshFix() async throws {
        let origin = GeoPoint(latitude: 40, longitude: -83)
        let reference = try XCTUnwrap(ListenerHeight(meters: 2, time: 5, origin: origin))
        var target = AircraftSnapshot(uptime: 6, source: .dji, connected: true, flying: true,
                                      altitudeMeters: 12)
        XCTAssertEqual(try XCTUnwrap(reference.elevation(now: 6, location: origin,
            aircraft: target, distance: 10)), 45, accuracy: 1e-6)
        XCTAssertNil(reference.elevation(now: 6, location: GeoPoint(latitude: 40.001, longitude: -83),
                                         aircraft: target, distance: 10))
        XCTAssertNil(reference.elevation(now: 9, location: origin, aircraft: target, distance: 10))
        target.uptime = 126
        XCTAssertNil(reference.elevation(now: 126, location: origin, aircraft: target, distance: 10))
        XCTAssertNil(ListenerHeight(meters: .nan, time: 5, origin: origin))
        let model = AppModel()
        model.measuredHeight = "2"
        model.listenerHeight = reference
        model.switchMode(.dji)
        XCTAssertNil(model.listenerHeight)
        XCTAssertTrue(model.measuredHeight.isEmpty)
    }

    @MainActor func testDiagnosticSamplingAndPrivacy() async throws {
        let model = AppModel()
        for now in [5.0, 5.1, 6.0, 9.0] {
            model.profile.sample(now: now, pairedFresh: true, gimbalFresh: false)
        }
        model.prepareDeviceDiagnosticSummary()
        let url = try XCTUnwrap(model.deviceDiagnosticsURL)
        defer { try? FileManager.default.removeItem(at: url) }
        let data = try Data(contentsOf: url)
        let json = try XCTUnwrap(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        let profile = try XCTUnwrap(json["session_profile"] as? [String: Any])
        XCTAssertEqual(profile["paired_fresh_samples"] as? Int, 3)
        XCTAssertEqual(profile["max_sample_gap_s"] as? Double, 3)
        XCTAssertEqual(profile["duration_s"] as? Double, 4)
        XCTAssertNotNil(profile["mean_cpu_cores"])
        XCTAssertNil(json["location"])
        XCTAssertNil(json["measuredHeight"])
    }
}

extension IntegrationTests {
    @MainActor func testUnresolvedPitchForcesNewSession() async throws {
        var session = PitchSession()
        let token = try XCTUnwrap(session.begin())
        XCTAssertTrue(session.invalidate())
        XCTAssertTrue(session.requiresReconnect)
        XCTAssertFalse(session.complete(token))
        XCTAssertNil(session.begin())
        session = PitchSession()
        let newToken = try XCTUnwrap(session.begin())
        XCTAssertFalse(session.complete(token))
        XCTAssertTrue(session.complete(newToken))
    }
    @MainActor func testUncertainAndTiltedCueSuppression() async {
        let pose = HeadPose(yaw: 0, pitch: 0, roll: 0)
        XCTAssertTrue(ListenerHeight.directionReliable(accuracy: 2, range: 20, pose: pose))
        XCTAssertFalse(ListenerHeight.directionReliable(accuracy: 100, range: 200, pose: pose))
        XCTAssertFalse(ListenerHeight.directionReliable(accuracy: 2, range: 4, pose: pose))
        XCTAssertFalse(ListenerHeight.directionReliable(accuracy: 1, range: 20,
            pose: HeadPose(yaw: 0, pitch: 15, roll: 0)))
        XCTAssertNil(ListenerHeight(meters: 1, time: 1, origin: .init(latitude: 0, longitude: 0), accuracy: 6))
    }
}

extension IntegrationTests {
    func testDisconnectInvalidatesDecoderWithoutNextPacket() throws {
        let pipeline = H264VideoDecodePipeline()
        let bus = try SpatialBus()
        let ingress = VideoPacketPublisher(bus: bus, onDiscontinuity: { pipeline.markDiscontinuity() })
        ingress.markDiscontinuity()
        XCTAssertEqual(pipeline.snapshot().epoch, 1)
        ingress.close()
        XCTAssertEqual(pipeline.snapshot().epoch, 2)
    }
}

extension IntegrationTests {
    func testProtectedClipWireFormat() throws {
        let header = LumaCapture.header(0x0102, width: 2, height: 3)
        XCTAssertEqual(header.count, 32)
        XCTAssertEqual(header.prefix(8), Data("ASLUMA01".utf8))
        XCTAssertEqual(Array(header[8..<10]), [2, 1])
        XCTAssertEqual(header[16], 2)
        XCTAssertEqual(header[24], 3)
        let capture = LumaCapture()
        let path = try capture.start()
        defer { try? FileManager.default.removeItem(at: path) }
        capture.interrupt()
        XCTAssertEqual(capture.stop(), 1)
    }
}

extension IntegrationTests {
    func testCallbackFailureAndLateCallbackDoNotCrossSessions() {
        let pipeline = H264VideoDecodePipeline()
        pipeline.deliver(nil, at: .invalid, epoch: 0, formatGeneration: 0)
        XCTAssertEqual(pipeline.snapshot().callbackFailures, 1)
        pipeline.markDiscontinuity()
        pipeline.deliver(nil, at: .invalid, epoch: 0, formatGeneration: 0)
        XCTAssertEqual(pipeline.snapshot().epoch, 2)
        XCTAssertEqual(pipeline.snapshot().expired, 1)
        XCTAssertEqual(pipeline.snapshot().callbackFailures, 1)
        XCTAssertEqual(pipeline.snapshot().decoded, 0)
    }

    func testLumaPlaneRespectsStrideAndStopsOnGap() throws {
        let writer = LumaCapture()
        let url = try writer.start()
        defer { try? FileManager.default.removeItem(at: url) }
        var buffer: CVPixelBuffer?
        XCTAssertEqual(CVPixelBufferCreate(nil, 34, 24, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
                                           nil, &buffer), kCVReturnSuccess)
        let image = try XCTUnwrap(buffer)
        XCTAssertEqual(CVPixelBufferLockBaseAddress(image, []), kCVReturnSuccess)
        let base = try XCTUnwrap(CVPixelBufferGetBaseAddressOfPlane(image, 0))
        let stride = CVPixelBufferGetBytesPerRowOfPlane(image, 0)
        for y in 0..<24 { memset(base.advanced(by: y * stride), Int32(y), 34) }
        CVPixelBufferUnlockBaseAddress(image, [])
        writer.submit(image, stamp: 101)
        writer.interrupt()
        writer.submit(image, stamp: 202)
        XCTAssertEqual(writer.stop(), 1)
        let data = try Data(contentsOf: url)
        XCTAssertEqual(data.count, 32 + 34*24)
        XCTAssertEqual(data.suffix(34), Data(repeating: 23, count: 34))
    }
}

extension IntegrationTests {
    func testLumaRecorderSharesBusBudgetAndRecoversWithoutStaleState() throws {
        let budget = try XCTUnwrap(NativeResourceBudget(limitBytes: 65536))
        var bus: SpatialBus? = try SpatialBus(sharedBudget: budget)
        _ = bus?.publish(stream: .video, timestampNanoseconds: 1, payload: Data(repeating: 5, count: 65535))
        XCTAssertEqual(budget.usage?.liveBytes, 65535)

        let writer = LumaCapture(budget: budget)
        let url = try writer.start()
        defer { try? FileManager.default.removeItem(at: url) }
        var buffer: CVPixelBuffer?
        XCTAssertEqual(CVPixelBufferCreate(nil, 34, 24, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
                                           nil, &buffer), kCVReturnSuccess)
        let image = try XCTUnwrap(buffer)
        writer.submit(image, stamp: 101) // Process-wide logical budget rejects before queueing.
        XCTAssertEqual(budget.usage?.liveBytes, 65535)
        XCTAssertEqual(budget.usage?.rejected, 1)
        bus = nil
        XCTAssertEqual(budget.usage?.liveBytes, 0)
        writer.submit(image, stamp: 101) // Exact retry must still succeed.
        XCTAssertEqual(writer.stop(), 1)
        XCTAssertEqual(budget.usage?.liveBytes, 0)
        let data = try Data(contentsOf: url)
        XCTAssertEqual(data.count, 32 + 34*24)
        XCTAssertEqual(data[8], 101)
    }

    func testLumaRecorderReleasesPermitOnRejectedTimestampAndMissingBudget() throws {
        let budget = try XCTUnwrap(NativeResourceBudget(limitBytes: 65536))
        let writer = LumaCapture(budget: budget)
        let url = try writer.start()
        defer { try? FileManager.default.removeItem(at: url) }
        var buffer: CVPixelBuffer?
        XCTAssertEqual(CVPixelBufferCreate(nil, 34, 24, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
                                           nil, &buffer), kCVReturnSuccess)
        writer.submit(try XCTUnwrap(buffer), stamp: 0)
        XCTAssertEqual(writer.stop(), 1)
        XCTAssertGreaterThan(try XCTUnwrap(budget.usage).highWaterBytes, 0)
        XCTAssertEqual(budget.usage?.liveBytes, 0)
        XCTAssertEqual(try Data(contentsOf: url).count, 0)
        XCTAssertThrowsError(try LumaCapture(budget: nil).start())
    }
}
