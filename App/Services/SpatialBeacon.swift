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
