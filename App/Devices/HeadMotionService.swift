import Foundation
import CoreMotion
import AeroSpatialCore

@MainActor
final class HeadMotionService {
    var onSample: ((HeadSample) -> Void)?
    var onStatus: ((String) -> Void)?
    var onActiveChange: ((Bool) -> Void)?
    private var manager: CMHeadphoneMotionManager?
    private let queue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "AeroSpatial.HeadMotion"
        queue.maxConcurrentOperationCount = 1
        return queue
    }()

    private let delivery = LatestDelivery<HeadSample>()
    private var generation: UInt64 = 0
    var overwritten: UInt64 { delivery.overwritten }

    func start() {
        manager?.stopDeviceMotionUpdates()
        manager = nil
        generation = delivery.reset()
        let token = generation
        let mailbox = delivery
        let manager = CMHeadphoneMotionManager()
        self.manager = manager
        guard manager.isDeviceMotionAvailable else {
            onActiveChange?(false)
            onStatus?("No compatible headphone motion source. Pair supported AirPods and try again.")
            return
        }
        manager.startDeviceMotionUpdates(to: queue) { [weak self] motion, error in
            if let error = error {
                Task { @MainActor [weak self] in
                    guard self?.generation == token else { return }
                    self?.stop()
                    self?.onStatus?("Head motion: \(error.localizedDescription)")

                }
                return
            }
            guard let motion = motion else { return }
            let degrees = 180.0 / Double.pi
            let sample = HeadSample(uptime: motion.timestamp,
                                    pose: HeadPose(yaw: motion.attitude.yaw * degrees,
                                                   pitch: motion.attitude.pitch * degrees,
                                                   roll: motion.attitude.roll * degrees))
            guard mailbox.offer(sample, generation: token) else { return }
            Task { @MainActor [weak self] in
                guard let value = mailbox.take(generation: token) else { return }
                self?.onSample?(value)
            }
        }
        onActiveChange?(true)
        onStatus?("Headphone motion stream started. Calibrate before enabling gimbal control.")
    }

    func stop() {
        generation = delivery.reset()
        manager?.stopDeviceMotionUpdates()
        manager = nil
        onActiveChange?(false)
        onStatus?("Headphone motion stopped.")
    }
}
