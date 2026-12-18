import ARKit
import AeroSpatialCore
import Foundation

/// Separate opt-in iPhone camera source; never receives DJI video packets.
final class PhoneClockCapture: NSObject, ARSessionDelegate, @unchecked Sendable {
    private let writer: LumaCapture
    private let delivery = DispatchQueue(label: "AeroSpatial.PhoneCaptureClock", qos: .utility)
    private let lock = NSLock()
    private var session: ARSession?
    private var admission = PassiveCaptureClock()
    private var invalid = false
    private var observed = false
    private var url: URL?

    init(budget: NativeResourceBudget?) { writer = LumaCapture(budget: budget) }

    func start() throws {
        guard ARWorldTrackingConfiguration.isSupported else { throw CocoaError(.featureUnsupported) }
        let output = try writer.start(withCaptureClock: true)
        let next = ARSession()
        next.delegateQueue = delivery
        next.delegate = self
        lock.lock()
        session = next
        url = output
        admission = PassiveCaptureClock()
        invalid = false
        observed = false
        lock.unlock()
        next.run(ARWorldTrackingConfiguration())
    }

    func stop() -> URL? {
        lock.lock()
        let prior = session
        let result = !invalid && observed ? url : nil
        session = nil
        url = nil
        admission.interrupt()
        lock.unlock()
        prior?.pause()
        prior?.delegate = nil
        return writer.stop() == 0 ? result : nil
    }

    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        let arrival = DispatchTime.now().uptimeNanoseconds
        lock.lock()
        defer { lock.unlock() }
        guard self.session === session, !invalid else { return }
        do {
            // The platform's frame capture time and local callback clock
            // are distinct. Neither is substituted for the other.
            let observedClock = try admission.consume(captureSeconds: frame.timestamp, receiptNanoseconds: arrival)
            writer.submit(frame.capturedImage, captureClock: observedClock)
            observed = true
        } catch {
            invalid = true
            admission.interrupt()
            writer.interrupt()
        }
    }

    func sessionWasInterrupted(_ session: ARSession) { invalidate(session) }
    func session(_ session: ARSession, didFailWithError error: Error) { invalidate(session) }

    private func invalidate(_ source: ARSession) {
        lock.lock()
        defer { lock.unlock() }
        guard source === session else { return }
        invalid = true
        admission.interrupt()
        writer.interrupt()
    }
}
