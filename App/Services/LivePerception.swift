import AeroSpatialCore
import CoreML
import CoreVideo
import Foundation
import Vision

/// Consecutive inference failures quarantine only this optional classifier.
/// Load or reset explicitly to resume. Bus congestion is accounted separately.
struct InferenceHealth {
    private(set) var failures = 0
    var quarantined: Bool { failures >= 3 }

    mutating func record(success: Bool) {
        guard !quarantined else { return }
        failures = success ? 0 : failures + 1
    }
}

/// A single borrowed pixel buffer may be retained. No video is saved here.
final class LivePerception: @unchecked Sendable {
    struct Output: Codable {
        let model: String
        let label: String
        let confidence: Float
        let receipt: UInt64
    }
    struct Statistics {
        var completed: UInt64 = 0
        var skipped: UInt64 = 0
        var failed: UInt64 = 0
        var latest: Output?
        var quarantined = false
        var publishFailures: UInt64 = 0
    }
    // The decoder hands off a retained, read-only buffer. The only consumer
    // after the callback returns runs on this service's serial worker.
    private struct ReadOnlyFrame: @unchecked Sendable {
        let pixels: CVPixelBuffer
    }
    private let queue = DispatchQueue(label: "AeroSpatial.Vision", qos: .utility)
    private let lock = NSLock()
    private var generation: UInt64 = 0
    private var enabled = false
    private var busy = false
    private var last: UInt64 = 0
    private var stats = Statistics()
    private var health = InferenceHealth()
    private var classifier: (VNCoreMLModel, String)?
    let latency = NativeRuntimeMetrics(deadlineNanoseconds: 250_000_000)

    func configure(enabled: Bool) {
        lock.lock()
        defer { lock.unlock() }
        generation &+= 1
        self.enabled = enabled
        stats.latest = nil
        last = 0
    }

    func resetHealth() {
        lock.lock()
        defer { lock.unlock() }
        generation &+= 1
        health = InferenceHealth()
        stats.latest = nil
        last = 0
    }

    /// A preloaded, trusted image classifier can replace the system Vision classifier.
    func install(_ runner: CoreMLModelRunner) throws {
        guard runner.declaration.inputStream == .video, runner.declaration.outputStream == .perception
            else { throw CoreMLModelRunner.Failure.invalidManifest }
        let classifier = try runner.visionClassifier()
        lock.lock()
        defer { lock.unlock() }
        generation &+= 1
        stats.latest = nil
        health = InferenceHealth()
        self.classifier = (classifier, runner.declaration.identifier + "@" + runner.declaration.revision)
    }

    func snapshot() -> Statistics {
        lock.lock()
        defer { lock.unlock() }
        var result = stats
        result.quarantined = health.quarantined
        let now = DispatchTime.now().uptimeNanoseconds
        if let output = result.latest, now < output.receipt || now - output.receipt > 1_000_000_000 {
            result.latest = nil
        }
        return result
    }

    func submit(_ pixels: CVPixelBuffer, receipt: UInt64, bus: SpatialBus?) {
        lock.lock()
        guard enabled else { lock.unlock(); return }
        let heat = ProcessInfo.processInfo.thermalState
        guard !health.quarantined, !busy, let bus, heat != .critical, heat != .serious,
              receipt > last, last == 0 || receipt - last >= 250_000_000,
              CVPixelBufferGetDataSize(pixels) <= 64 * 1024 * 1024 else {
            stats.skipped &+= 1
            lock.unlock()
            return
        }
        last = receipt
        let token = generation
        let custom = classifier
        busy = true
        lock.unlock()
        let frame = ReadOnlyFrame(pixels: pixels)
        queue.async { [self] in
            let start = DispatchTime.now().uptimeNanoseconds
            let result: Output? = autoreleasepool {
                do {
                    let request: VNRequest
                    if let custom { request = VNCoreMLRequest(model: custom.0) }
                    else { request = VNClassifyImageRequest() }
                    let handler = VNImageRequestHandler(cvPixelBuffer: frame.pixels, options: [:])
                    try handler.perform([request])
                    guard let classes = request.results as? [VNClassificationObservation],
                          let first = classes.max(by: { $0.confidence < $1.confidence }),
                          first.confidence.isFinite, (0...1).contains(first.confidence),
                          !first.identifier.isEmpty, first.identifier.utf8.count <= 512 else { return nil }
                    return Output(model: custom?.1 ?? "vision-classify-\(request.revision)",
                                  label: first.identifier, confidence: first.confidence, receipt: receipt)
                } catch { return nil }
            }
            let now = DispatchTime.now().uptimeNanoseconds
            _ = latency?.record(now - start)
            lock.lock()
            defer { busy = false; lock.unlock() }
            guard enabled, generation == token, now >= receipt, now - receipt <= 1_000_000_000 else {
                stats.skipped &+= 1
                return
            }
            health.record(success: result != nil)
            guard let result else {
                stats.failed &+= 1
                stats.latest = nil
                return
            }
            guard let data = try? JSONEncoder().encode(result),
                  bus.publishPerception(data, timestampNanoseconds: receipt,
                      clockDomain: SensorClock.host, modelID: custom == nil ? 1 : 2,
                      quality: [.valid, .clockEstimated, .lowConfidence]) else {
                stats.publishFailures &+= 1
                return
            }
            stats.latest = result
            stats.completed &+= 1
        }
    }
}
