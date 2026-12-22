import AeroSpatialNative
import Foundation

/// Logical bytes held by cooperating app components, not process or driver RSS.
public final class NativeResourceBudget: @unchecked Sendable {
    let handle: OpaquePointer

    public init?(limitBytes: UInt64) {
        guard let handle = as_resource_governor_create(limitBytes) else { return nil }
        self.handle = handle
    }

    deinit { as_resource_governor_destroy(handle) }

    public struct Usage: Sendable {
        public let liveBytes: UInt64
        public let highWaterBytes: UInt64
        public let rejected: UInt64
    }

    public var usage: Usage? {
        var report = ASResourceReport()
        guard as_resource_governor_report(handle, &report) != 0 else { return nil }
        return Usage(liveBytes: report.live_bytes, highWaterBytes: report.high_water_bytes,
                     rejected: report.rejected)
    }

    /// Reserve the pixel-buffer footprint and recording scratch before retaining a frame.
    public func reserveLumaCapture(width: Int, height: Int, lumaStride: Int, lumaRows: Int,
                                   chromaStride: Int, chromaRows: Int, allocationBytes: Int) -> Permit? {
        guard let w = UInt64(exactly: width), let h = UInt64(exactly: height),
              let ys = UInt64(exactly: lumaStride), let yr = UInt64(exactly: lumaRows),
              let uvs = UInt64(exactly: chromaStride), let uvr = UInt64(exactly: chromaRows),
              let size = UInt64(exactly: allocationBytes) else { return nil }
        let bytes = as_resource_luma_capture_bytes(w, h, ys, yr, uvs, uvr, size)
        // Two recorder slots may charge at most 64 MiB, preserving the app
        // bus's existing independent 64 MiB allowance within its 128 MiB budget.
        guard bytes > 0, bytes <= 32 * 1024 * 1024,
              let permit = as_resource_permit_acquire(handle, UInt32(AS_RESOURCE_VIDEO), bytes)
              else { return nil }
        return Permit(permit)
    }

    public final class Permit: @unchecked Sendable {
        private let lock = NSLock()
        private var pointer: OpaquePointer?
        fileprivate init(_ pointer: OpaquePointer) { self.pointer = pointer }
        deinit { release() }

        public func release() {
            lock.lock()
            defer { lock.unlock() }
            if let pointer {
                as_resource_permit_release(pointer)
                self.pointer = nil
            }
        }
    }
}
