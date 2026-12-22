import AVFoundation
import CoreVideo
import CryptoKit
import Foundation

@main
struct RecordedVideoTimeline {
    static func main() async throws {
        guard CommandLine.arguments.count == 3 else {
            throw CocoaError(.fileReadInvalidFileName)
        }
        let input = URL(fileURLWithPath: CommandLine.arguments[1])
        let output = URL(fileURLWithPath: CommandLine.arguments[2])
        let handle = try FileHandle(forReadingFrom: input)
        defer { try? handle.close() }
        var digest = SHA256()
        while let chunk = try handle.read(upToCount: 1024 * 1024), !chunk.isEmpty {
            digest.update(data: chunk)
        }
        let sha = digest.finalize().map { String(format: "%02x", $0) }.joined()
        let asset = AVURLAsset(url: input)
        let tracks = try await asset.loadTracks(withMediaType: .video)
        guard tracks.count == 1, let track = tracks.first else {
            throw CocoaError(.fileReadCorruptFile)
        }
        let reader = try AVAssetReader(asset: asset)
        let decode = AVAssetReaderTrackOutput(track: track, outputSettings: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
        ])
        guard reader.canAdd(decode) else { throw CocoaError(.fileReadCorruptFile) }
        decode.alwaysCopiesSampleData = false
        reader.add(decode)
        guard reader.startReading() else { throw reader.error ?? CocoaError(.fileReadCorruptFile) }
        var presentation = [Double]()
        while let sample = decode.copyNextSampleBuffer() {
            guard CMSampleBufferGetImageBuffer(sample) != nil else {
                throw CocoaError(.fileReadCorruptFile)
            }
            let seconds = CMSampleBufferGetPresentationTimeStamp(sample).seconds
            guard seconds.isFinite else { throw CocoaError(.fileReadCorruptFile) }
            presentation.append(seconds)
        }
        guard reader.status == .completed, !presentation.isEmpty else {
            throw reader.error ?? CocoaError(.fileReadCorruptFile)
        }
        let result: [String: Any] = [
            "source_sha256": sha,
            "presentation_seconds": presentation,
            "decoder": "AVAssetReader",
            "provenance": "decoded-file-presentation-time"
        ]
        let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: output, options: [.withoutOverwriting])
        print("Decoded \(presentation.count) frames with original file presentation timestamps")
    }
}
