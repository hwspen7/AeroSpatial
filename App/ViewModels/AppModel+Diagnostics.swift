import AVFoundation
import Foundation
import OSLog
import AeroSpatialCore

@MainActor
extension AppModel {
    /// Independently sampled, opt-in local console observations. No worker
    /// commands, image payload, coordinates, keys, or device identifier.
    func toggleStudioDiagnostics() {
        if studioDiagnosticsEnabled {
            studioDiagnosticsTask?.cancel()
            studioDiagnosticsTask = nil
            studioDiagnosticsEnabled = false
            return
        }
        let logger = Logger(subsystem: "AeroSpatial", category: "StudioDiagnostics")
        studioDiagnosticsEnabled = true
        studioDiagnosticsTask = Task { [weak self] in
            var sequence: UInt64 = 0
            var stream = UUID().uuidString.lowercased()
            var priorSimulation: Bool?
            while !Task.isCancelled {
                guard let self else { return }
                let snapshot = self.videoDecoder.snapshot()
                let simulation = self.mode == .simulation
                if let priorSimulation, priorSimulation != simulation {
                    stream = UUID().uuidString.lowercased()
                    sequence = 0
                }
                priorSimulation = simulation
                sequence += 1
                let observation = StudioDeviceDiagnostic(stream: stream, sequence: sequence,
                    wallMilliseconds: UInt64(max(0, Date().timeIntervalSince1970 * 1_000)),
                    uptimeNanoseconds: DispatchTime.now().uptimeNanoseconds,
                    source: simulation ? .simulation : .deviceAdapter,
                    connected: !simulation && self.aircraft.connected,
                    decodedFrames: snapshot.decoded, callbackFailures: snapshot.callbackFailures,
                    thermalLevel: ProcessInfo.processInfo.thermalState.rawValue)
                if let line = try? observation.wireLine() { logger.notice("\(line, privacy: .public)") }
                do { try await Task.sleep(for: .seconds(1)) }
                catch { return }
            }
        }
    }

    func togglePhoneClockCapture() {
        if phoneClockCaptureActive || phoneClockCaptureRequest != nil {
            finishPhoneClockCapture()
            return
        }
        phoneClockCaptureURL = nil
        phoneClockCaptureRequest = Task { [weak self] in
            let permitted: Bool
            switch AVCaptureDevice.authorizationStatus(for: .video) {
            case .authorized: permitted = true
            case .notDetermined: permitted = await AVCaptureDevice.requestAccess(for: .video)
            default: permitted = false
            }
            guard let self, !Task.isCancelled else { return }
            self.phoneClockCaptureRequest = nil
            guard permitted else { self.show("iPhone camera permission is required."); return }
            do {
                try self.phoneClock.start()
                self.phoneClockCaptureActive = true
                self.show("Passive iPhone capture clock recording started.")
            } catch { self.show("iPhone camera capture is unavailable on this device.") }
        }
    }

    func finishPhoneClockCapture() {
        phoneClockCaptureRequest?.cancel()
        phoneClockCaptureRequest = nil
        guard phoneClockCaptureActive else { return }
        phoneClockCaptureActive = false
        phoneClockCaptureURL = phoneClock.stop()
        if phoneClockCaptureURL == nil {
            show("Interrupted, incomplete or missing phone clock capture. Start a separate capture.")
        }
    }

    func sessionVideoCounters() -> [UInt64] {
        let accepted = decodedFrameEvidence.snapshot().accepted
        let decode = videoDecoder.snapshot()
        return [accepted, decode.decoded, decode.submitted, videoPacketPublisher?.snapshot().accessUnits ?? 0]
    }

    /// Explicit user-controlled export. Never includes media, GPS, secret app
    /// keys, absolute wall time or persistent device identifiers.
    func prepareDeviceDiagnosticSummary() {
        let frame = decodedFrameEvidence.snapshot()
        let decode = videoDecoder.snapshot()
        let video = videoPacketPublisher?.snapshot()
        let decodeReport = decodeLatency?.report()
        let inference = perception.snapshot()
        let clock = controlCadence?.diagnostic()
        let window = profile.report
        let report: [String: Any] = [
            "schema": 1,
            "session_profile": window,
            "window_id": window["window_id"] ?? "",
            "host_clock_domain": 2,
            "pair_skew_s": pairedSkew ?? -1,
            "maximum_pair_skew_s": 0.25,
            "evidence_class": "device_observation_not_attestation",
            "includes_camera_capture_time": false,
            "source": mode.rawValue,
            "physical_aircraft_connected": mode == .dji && aircraft.connected,
            "headphone_motion_active": headMotionActive,
            "head_samples_coalesced": motion.overwritten,
            "telemetry_queue_losses": adapter.droppedUpdates,
            "decode_lifetime_p95_upper_ns": decodeReport?.p95_upper_ns ?? 0,
            "decode_lifetime_p99_upper_ns": decodeReport?.p99_upper_ns ?? 0,
            "recording": recording,
            "armed": armed,
            "decoded_frames_accepted": frame.accepted,
            "decoded_frames_invalid": frame.invalid,
            "decoded_frames_out_of_order": frame.outOfOrder,
            "decoded_frames_stale": frame.stale,
            "decoded_width": frame.width,
            "decoded_height": frame.height,
            "host_receipt_to_decode_max_ns": frame.maximumReceiptToDecodeNanoseconds,
            "decoder_submitted": decode.submitted,
            "decoder_decoded": decode.decoded,
            "decoder_callback_failures": decode.callbackFailures,
            "decoder_expired": decode.expired,
            "decoder_failed": decode.rejected,
            "decoder_queue_dropped": decode.queueDropped,
            "encoded_callback_admitted": video?.queued ?? 0,
            "complete_access_units": video?.accessUnits ?? 0,
            "video_queue_p95_upper_ns": video?.queueP95Nanoseconds ?? 0,
            "video_expired": video?.expired ?? 0,
            "control_delivery_p95_upper_ns": clock?.p95UpperNanoseconds ?? 0,
            "control_coalesced_ticks": clock?.missed ?? 0,
            "vision_completed": inference.completed,
            "vision_skipped": inference.skipped,
            "vision_failed": inference.failed,
            "vision_quarantined": inference.quarantined,
            "vision_publish_failures": inference.publishFailures,
            "vision_p99_upper_ns": perception.latency?.report()?.p99_upper_ns ?? 0,
            "thermal_level": ProcessInfo.processInfo.thermalState.rawValue
        ]
        do {
            let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            let file = FileManager.default.temporaryDirectory
                .appendingPathComponent("aerospatial-device-diagnostics-\(UUID().uuidString).json")
            try data.write(to: file, options: [.atomic, .completeFileProtection])
            deviceDiagnosticsURL = file
            show("Prepared device diagnostic summary for optional sharing.")
        } catch {
            deviceDiagnosticsURL = nil
            show("Could not prepare device diagnostic summary: \(error.localizedDescription)")
        }
    }
}
