import AeroSpatialCore
import AVFoundation
import Foundation

/// Explicit short headphone beacon. Never infer vertical separation from
/// aircraft takeoff-relative altitude and phone ellipsoid altitude.
@MainActor
final class SpatialBeacon {
    private let engine = AVAudioEngine()
    private let environment = AVAudioEnvironmentNode()
    private let player = AVAudioPlayerNode()
    private var tone: AVAudioPCMBuffer?

    func play(azimuth: Double, elevation: Double = 0) throws {
        guard azimuth.isFinite, elevation.isFinite, abs(elevation) <= 90,
              AVAudioSession.sharedInstance().currentRoute.outputs.contains(where: {
                  [.headphones, .bluetoothA2DP, .bluetoothLE].contains($0.portType)
              }) else { throw AdapterError.unavailable("Connect headphones to preview the direction.") }
        if tone == nil {
            guard let format = AVAudioFormat(standardFormatWithSampleRate: 44100, channels: 1),
                  let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 8820),
                  let samples = buffer.floatChannelData?[0] else {
                throw AdapterError.unavailable("Audio buffer unavailable.")
            }
            buffer.frameLength = buffer.frameCapacity
            for i in 0..<Int(buffer.frameLength) {
                let t = Double(i) / 44100
                let envelope = sin(Double.pi * t / 0.2)
                samples[i] = Float(0.12 * envelope * envelope * sin(2 * Double.pi * (650 + 900 * t) * t))
            }
            engine.attach(environment)
            engine.attach(player)
            engine.connect(player, to: environment, format: format)
            engine.connect(environment, to: engine.mainMixerNode, format: nil)
            player.renderingAlgorithm = .HRTF
            tone = buffer
        }
        let a = azimuth * .pi / 180, e = elevation * .pi / 180
        player.position = AVAudio3DPoint(x: Float(sin(a) * cos(e)), y: Float(sin(e)),
                                         z: Float(-cos(a) * cos(e)))
        if !engine.isRunning { try engine.start() }
        player.stop()
        if let tone { player.scheduleBuffer(tone); player.play() }
    }

    func stop() {
        guard tone != nil else { return }
        player.stop()
        engine.stop()
    }
}

/// A stationary listener's independently measured height relative to the
/// aircraft takeoff plane. Never substitute phone GPS altitude.
struct ListenerHeight {
    let meters: Double
    let time: Double
    let origin: GeoPoint
    let initialAccuracy: Double

    static func directionReliable(accuracy: Double?, range: Double, pose: HeadPose) -> Bool {
        guard let accuracy, accuracy.isFinite, accuracy > 0, range.isFinite,
              pose.isFinite, abs(pose.pitch) <= 10, abs(pose.roll) <= 10 else { return false }
        return accuracy <= min(5, range * 0.25)
    }

    init?(meters: Double, time: Double, origin: GeoPoint, accuracy: Double = 0) {
        guard meters.isFinite, abs(meters) <= 500, time.isFinite, time >= 0,
              accuracy.isFinite, (0...2.5).contains(accuracy), origin.isValid else { return nil }
        self.meters = meters
        self.time = time
        self.origin = origin
        self.initialAccuracy = accuracy
    }

    func valid(now: Double, location: GeoPoint, aircraft: AircraftSnapshot, accuracy: Double = 0) -> Bool {
        guard ObservationPolicy.fresh(time, at: now, limit: 120),
              aircraft.connected, ObservationPolicy.fresh(aircraft.uptime, at: now),
              aircraft.altitudeMeters?.isFinite == true,
              let moved = Geodesy.relativePosition(from: origin, to: location, observerHeadingDegrees: 0)
              else { return false }
        return accuracy.isFinite && accuracy >= 0 && moved.distanceMeters + initialAccuracy + accuracy <= 5
    }

    func elevation(now: Double, location: GeoPoint, aircraft: AircraftSnapshot,
                   distance: Double, accuracy: Double = 0) -> Double? {
        guard valid(now: now, location: location, aircraft: aircraft, accuracy: accuracy),
              let height = aircraft.altitudeMeters,
              distance.isFinite, distance > 0 else { return nil }
        return atan2(height - meters, distance) * 180 / .pi
    }
}
