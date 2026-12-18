import CoreVideo
import Foundation

/// Explicit opt-in local capture. Each protected clip has one resolution and
/// one source generation. Times are host receipt ns, never camera exposure.
final class LumaCapture: @unchecked Sendable {
    private let worker = DispatchQueue(label: "AeroSpatial.Luma", qos: .utility)
    private let slots = DispatchSemaphore(value: 2)
    private let lock = NSLock()
    private var file: FileHandle?
    private var remaining = 0
    private var previous: UInt64 = 0
    private var shape: [Int] = []
    private var active = false
    private var losses = 0

    static func header(_ stamp: UInt64, width: Int, height: Int) -> Data {
        var data = Data("ASLUMA01".utf8)
        for number in [stamp, UInt64(width), UInt64(height)] {
            var little = number.littleEndian
            withUnsafeBytes(of: &little) { data.append(contentsOf: $0) }
        }
        return data
    }

    func start() throws -> URL {
        stop()
        var url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".asluma")
        try Data().write(to: url, options: [.completeFileProtection, .withoutOverwriting])
        var flags = URLResourceValues()
        flags.isExcludedFromBackup = true
        try url.setResourceValues(flags)
        file = try FileHandle(forWritingTo: url)
        previous = 0
        remaining = 256 * 1024 * 1024
        shape = []
        lock.lock()
        losses = 0
        active = true
        lock.unlock()
        return url
    }

    func submit(_ pixels: CVPixelBuffer, stamp: UInt64) {
        lock.lock()
        defer { lock.unlock() }
        guard active else { return }
        guard slots.wait(timeout: .now()) == .success else { losses += 1; return }
        worker.async { [self] in
            defer { slots.signal() }
            let w = CVPixelBufferGetWidth(pixels), h = CVPixelBufferGetHeight(pixels)
            guard let file, stamp > previous, w > 0, h > 0, w <= 4096, h <= 2160,
                  remaining >= 32 + w*h, shape.isEmpty || shape == [w, h],
                  CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
                  CVPixelBufferLockBaseAddress(pixels, .readOnly) == kCVReturnSuccess else { fail(); return }
            defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
            let stride = CVPixelBufferGetBytesPerRowOfPlane(pixels, 0)
            guard let base = CVPixelBufferGetBaseAddressOfPlane(pixels, 0), stride >= w else { fail(); return }
            var data = Self.header(stamp, width: w, height: h)
            data.reserveCapacity(32 + w*h)
            for y in 0..<h {
                data.append(base.advanced(by: y * stride).assumingMemoryBound(to: UInt8.self), count: w)
            }
            do {
                try file.write(contentsOf: data)
                previous = stamp
                shape = [w, h]
                remaining -= data.count
            } catch { fail() }
        }
    }

    private func fail() {
        lock.lock()
        losses += 1
        active = false
        lock.unlock()
    }

    @discardableResult
    func stop() -> Int {
        lock.lock()
        active = false
        lock.unlock()
        worker.sync {
            do { try file?.close() } catch { fail() }
            file = nil
        }
        lock.lock()
        defer { lock.unlock() }
        return losses
    }

    func interrupt() {
        lock.lock()
        if active { active = false; losses += 1 }
        lock.unlock()
    }
}
