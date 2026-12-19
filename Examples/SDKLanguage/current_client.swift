#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif
import AeroInstalledC

typealias Info = @convention(c) (UnsafeMutablePointer<ASNativeAbiInfo>?, Int) -> Int32
typealias Open = @convention(c) (UnsafePointer<CChar>?, Int, UnsafePointer<ASGraphHostModuleV1>?, Int, UInt64, UnsafeMutablePointer<OpaquePointer?>?) -> Int32
typealias Push = @convention(c) (OpaquePointer?, UnsafePointer<ASGraphStampV1>?, UnsafePointer<ASGraphPortV1>?, UnsafePointer<Double>?, Int) -> Int32
typealias Read = @convention(c) (OpaquePointer?, UnsafePointer<CChar>?, Int, Int32, UnsafeMutablePointer<ASGraphStampV1>?, UnsafeMutablePointer<ASGraphPortV1>?, UnsafeMutablePointer<Double>?, Int, UnsafeMutablePointer<UInt64>?) -> Int32
typealias Profile = @convention(c) (OpaquePointer?, UnsafePointer<CChar>?, Int, UnsafeMutablePointer<ASRuntimeReport>?) -> Int32
typealias Bracket = @convention(c) (UnsafePointer<ASIMUBracketEndpointV1>?, UnsafePointer<ASIMUBracketEndpointV1>?, UnsafePointer<ASIMUBracketTargetV1>?, UnsafeMutablePointer<Double>?, Int) -> Int32
typealias Close = @convention(c) (OpaquePointer?) -> Void

func need(_ ok: @autoclosure () -> Bool, _ label: String) {
    guard ok() else {
        label.withCString { _ = fputs($0, stderr) }
        _ = fputs("\n", stderr)
        exit(1)
    }
}

func load<T>(_ lib: UnsafeMutableRawPointer, _ name: String, _ t: T.Type) -> T {
    guard let address = dlsym(lib, name) else {
        need(false, "missing installed SDK symbol: \(name)")
        fatalError()
    }
    return unsafeBitCast(address, to: t)
}

func qualify(_ lib: UnsafeMutableRawPointer, _ minor: UInt32) {
    let info = load(lib, "as_native_abi_info", Info.self)
    let open = load(lib, "as_graph_open_host_v1", Open.self)
    let push = load(lib, "as_graph_push_v1", Push.self)
    let read = load(lib, "as_graph_read_v1", Read.self)
    let profile = load(lib, "as_graph_profile_v1", Profile.self)
    let bracket = load(lib, "as_imu_bracket_v1", Bracket.self)
    let close = load(lib, "as_graph_close_v1", Close.self)
    var abi = ASNativeAbiInfo()
    need(info(&abi, MemoryLayout<ASNativeAbiInfo>.size) == 1 && abi.major == 1 && abi.minor == minor, "wrong SDK ABI")

    let amplify: ASGraphHostProcessV1 = { _, input, widths, count, output, cap in
        guard let input, let widths, let output, count == 1, widths[0] == 3, cap == 3,
              let values = input[0] else { return 0 }
        for i in 0..<3 { output[i] = 2 * values[i] }
        return 1
    }
    var port = ASGraphPortV1(kind: 6, components: 3, unit: 6, frame_id: 17, version: 1)
    let manifest = "AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode out amplify 1 0 0\n"
    var graph: OpaquePointer?
    let opened = "amplify".withCString { name in
        withUnsafePointer(to: port) { inputPort in
            var module = ASGraphHostModuleV1()
            module.key = name
            module.key_size = 7
            module.version = 1
            module.input_mode = 0
            module.inputs = inputPort
            module.input_count = 1
            module.output = inputPort.pointee
            module.process = amplify
            return manifest.withCString { open($0, manifest.utf8.count, &module, 1, 1_000_000_000, &graph) }
        }
    }
    need(opened == Int32(AS_GRAPH_OK_V1) && graph != nil, "Swift graph open")
    defer { close(graph) }
    let epoch: UInt64 = 9_007_199_254_740_992
    var sent = ASGraphStampV1(stream: 1, domain: 2, sequence: 1, source_ns: 100, mapped_ns: epoch+3, arrival_ns: epoch+4, uncertainty_ns: 0)
    let inValues = [1.25, 2.5, -8.125]
    var out = [0.0, 0.0, 0.0]
    var received = ASGraphStampV1()
    var receivedPort = ASGraphPortV1()
    var state: UInt64 = 0
    need(push(graph, &sent, &port, inValues, 3) == Int32(AS_GRAPH_OK_V1), "Swift graph push")
    need(read(graph, "out", 3, 0, &received, &receivedPort, &out, 3, &state) == Int32(AS_GRAPH_OK_V1)
         && state == epoch+3 && received.mapped_ns == epoch+3 && received.sequence == 1
         && receivedPort.frame_id == 17 && out == [2.5, 5.0, -16.25], "Swift graph output")
    var report = ASRuntimeReport()
    need(profile(graph, "out", 3, &report) == Int32(AS_GRAPH_OK_V1) && report.samples == 1, "Swift graph profile")
    port.frame_id = 18
    out[0] = 31.0
    need(push(graph, &sent, &port, inValues, 3) == Int32(AS_GRAPH_INVALID_V1), "Swift wrong frame")
    need(read(graph, "out", 3, 0, &received, &receivedPort, &out, 3, &state) == Int32(AS_GRAPH_EMPTY_V1)
         && out[0] == 31.0, "Swift rejection must not emit a current result")
    need(read(graph, "out", 3, 1, &received, &receivedPort, &out, 3, &state) == Int32(AS_GRAPH_OK_V1)
         && received.mapped_ns == epoch+3, "Swift history must stay intact")

    let imu = ASGraphPortV1(kind: 1, components: 6, unit: 2, frame_id: 17, version: 1)
    var lo = ASIMUBracketEndpointV1(stamp: .init(stream: 2, domain: 2, sequence: 7, source_ns: 100, mapped_ns: epoch+1, arrival_ns: epoch+12, uncertainty_ns: 1),
                                    port: imu, reference_clock_id: 9, values: (2,4,6,8,10,12))
    var hi = ASIMUBracketEndpointV1(stamp: .init(stream: 2, domain: 2, sequence: 8, source_ns: 112, mapped_ns: epoch+13, arrival_ns: epoch+14, uncertainty_ns: 1),
                                    port: imu, reference_clock_id: 9, values: (14,16,18,20,22,24))
    var target = ASIMUBracketTargetV1(mapped_ns: epoch+5, uncertainty_ns: 1, watermark_ns: epoch+25, window_ns: 20, reference_clock_id: 9)
    var imuOut = Array(repeating: 0.0, count: 6)
    need(bracket(&lo, &hi, &target, &imuOut, 6) == Int32(AS_GRAPH_OK_V1)
         && zip(imuOut, [6.0,8,10,12,14,16]).allSatisfy { abs($0 - $1) < 1e-12 }, "Swift calibrated interpolation")
    imuOut = Array(repeating: 42.0, count: 6)
    need(bracket(&lo, &hi, &target, &imuOut, 5) == Int32(AS_GRAPH_INVALID_V1), "Swift short buffer rejection")
    hi.reference_clock_id = 11
    need(bracket(&lo, &hi, &target, &imuOut, 6) == Int32(AS_GRAPH_CLOCK_V1)
         && imuOut.allSatisfy { $0 == 42.0 }, "Swift clock rejection and no partial output")
    print("installed-swift-sdk: ABI 1.\(minor) passed")
}

guard CommandLine.arguments.count == 3, CommandLine.arguments[1].hasPrefix("/"),
      let minor = UInt32(CommandLine.arguments[2]), minor >= 6,
      let lib = dlopen(CommandLine.arguments[1], RTLD_NOW | RTLD_LOCAL),
      sdk_symbol_is_installed(dlsym(lib, "as_native_abi_info"), CommandLine.arguments[1]) == 1 else {
    need(false, "Swift must load the exact absolute SDK library")
    exit(2)
}
qualify(lib, minor)
dlclose(lib)
