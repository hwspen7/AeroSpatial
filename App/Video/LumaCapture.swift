import AeroSpatialCore
import CoreVideo
import Foundation

/// Explicit opt-in local capture. Each protected clip has one resolution and
/// one source generation. Times are host receipt ns, never camera exposure.
final class LumaCapture: @unchecked Sendable {
    private let budget: NativeResourceBudget?

    init(budget: NativeResourceBudget? = NativeResourceBudget(limitBytes: 128 * 1024 * 1024)) {
        self.budget = budget
    }

    // Published once from submit(), then accessed only on the serial writer.
    private final class PendingFrame: @unchecked Sendable {
        var pixels: CVPixelBuffer?
        let permit: NativeResourceBudget.Permit

        init(_ pixels: CVPixelBuffer, permit: NativeResourceBudget.Permit) {
            self.pixels = pixels
            self.permit = permit
        }

        func recycle() {
            pixels = nil
            permit.release()
        }
    }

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
        guard budget != nil else { throw CocoaError(.fileWriteUnknown) }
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
        let w = CVPixelBufferGetWidth(pixels), h = CVPixelBufferGetHeight(pixels)
        guard CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
              CVPixelBufferGetPlaneCount(pixels) == 2,
              let permit = budget?.reserveLumaCapture(
                width: w, height: h,
                lumaStride: CVPixelBufferGetBytesPerRowOfPlane(pixels, 0),
                lumaRows: CVPixelBufferGetHeightOfPlane(pixels, 0),
                chromaStride: CVPixelBufferGetBytesPerRowOfPlane(pixels, 1),
                chromaRows: CVPixelBufferGetHeightOfPlane(pixels, 1),
                allocationBytes: CVPixelBufferGetDataSize(pixels)) else {
            slots.signal()
            losses += 1
            return
        }
        let pending = PendingFrame(pixels, permit: permit)
        worker.async { [self, pending] in
            defer { pending.recycle(); slots.signal() }
            if let pixels = pending.pixels {
                write(pixels, stamp: stamp, width: w, height: h)
            }
        }
    }

    private func write(_ pixels: CVPixelBuffer, stamp: UInt64, width w: Int, height h: Int) {
        guard let file, stamp > previous,
              remaining >= 32 + w*h, shape.isEmpty || shape == [w, h],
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
