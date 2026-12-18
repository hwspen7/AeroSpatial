import Foundation
import XCTest
@testable import AeroSpatialCore

final class NativeTypedGraphTests: XCTestCase {
    let manifest = """
    AeroSpatialGraph 1
    source 1 2 6 3 6 17 1
    node first input 1 0 0
    node second relay 1 0 1 first

    """
    let port = NativeTypedGraph.Port(kind: 6, components: 3, unit: 6, frameID: 17, version: 1)
    var bindings: [NativeTypedGraph.Binding] {
        [.init("input", version: 1, operation: 1, port: port),
         .init("relay", version: 1, operation: 2, port: port)]
    }
    func testTypedManifestRunsAndRejectsOldEpochAndWrongFrame() throws {
        let graph = try NativeTypedGraph(manifest: manifest, bindings: bindings, deadlineNS: 1_000_000_000)
        XCTAssertNil(try graph.read("second"))
        XCTAssertEqual(try graph.profile("second").samples, 0)
        let t = NativeTypedGraph.Stamp(stream: 1, domain: 2, sequence: 1, source: 100, mapped: 100, arrival: 101,
                                       uncertainty: 1)
        try graph.push(t, port: port, values: [1, 2, 3])
        let row = try XCTUnwrap(graph.read("second"))
        XCTAssertEqual(row.stamp, t)
        XCTAssertEqual(row.stateNS, 100)
        XCTAssertEqual(row.values, [1, 2, 3])
        let actual = try graph.profile("second")
        XCTAssertEqual(actual.samples, 1)
        XCTAssertGreaterThan(actual.maximumNS, 0)
        XCTAssertLessThanOrEqual(actual.p95UpperNS, actual.p99UpperNS)
        XCTAssertThrowsError(try graph.profile("missing"))
        XCTAssertThrowsError(try graph.push(t, port: port, values: [1, 2, 3]))
        XCTAssertNil(try graph.read("second"))
        XCTAssertEqual(try graph.read("second", historical: true)?.port, port)
        XCTAssertThrowsError(try NativeTypedGraph(manifest: manifest.replacingOccurrences(of: "relay 1", with: "relay 2"),
                                                 bindings: bindings))
    }
    func testRegisteredHostModulesPreserveOrderedParentsAndRefuseNonfiniteOutput() throws {
        let manifest = "AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n"
            + "node a double 1 0 0\nnode b triple 1 0 0\nnode out delta 1 0 2 b a\n"
        let modules: [NativeTypedGraph.HostModule] = [
            .init("double", version: 1, mode: .source, inputs: [port], output: port) {
                $0[0].map { 2 * $0 }
            },
            .init("triple", version: 1, mode: .source, inputs: [port], output: port) {
                $0[0].map { 3 * $0 }
            },
            .init("delta", version: 1, mode: .parents, inputs: [port, port], output: port) { inputs in
                if inputs[0][0] < 0 { return [Double.nan, 0, 0] }
                return zip(inputs[0], inputs[1]).map { $0.0 - $0.1 }
            }
        ]
        let graph = try NativeTypedGraph(manifest: manifest, hostModules: modules, deadlineNS: 1_000_000_000)
        let t = NativeTypedGraph.Stamp(stream: 1, domain: 2, sequence: 1, source: 100, mapped: 100, arrival: 101,
                                       uncertainty: 1)
        try graph.push(t, port: port, values: [2, 4, -6])
        XCTAssertEqual(try graph.read("out")?.values, [2, 4, -6])
        let bad = NativeTypedGraph.Stamp(stream: 1, domain: 2, sequence: 2, source: 102, mapped: 102, arrival: 103,
                                         uncertainty: 1)
        XCTAssertThrowsError(try graph.push(bad, port: port, values: [-1, 4, 6]))
        XCTAssertNil(try graph.read("out"))
        XCTAssertEqual(try graph.read("out", historical: true)?.stamp, t)
    }

    func testIMUBracketKeepsLargeEpochAndRejectsClockOrUncertaintyMismatch() throws {
        let imu = NativeTypedGraph.Port(kind: 1, components: 6, unit: 2, frameID: 17, version: 1)
        let epoch: UInt64 = 1 << 53
        let lower = NativeTypedGraph.Stamp(stream: 2, domain: 2, sequence: 7, source: 100,
                                           mapped: epoch + 1, arrival: epoch + 12, uncertainty: 1)
        let upper = NativeTypedGraph.Stamp(stream: 2, domain: 2, sequence: 8, source: 112,
                                           mapped: epoch + 13, arrival: epoch + 14, uncertainty: 1)
        let a = NativeTypedGraph.IMUEndpoint(stamp: lower, port: imu, referenceClockID: 9,
                                            values: [2, 4, 6, 8, 10, 12])
        let b = NativeTypedGraph.IMUEndpoint(stamp: upper, port: imu, referenceClockID: 9,
                                            values: [14, 16, 18, 20, 22, 24])
        let result = try NativeTypedGraph.interpolateIMU(a, b, mappedNS: epoch + 5, uncertaintyNS: 1,
                                                         watermarkNS: epoch + 25, windowNS: 20,
                                                         referenceClockID: 9)
        XCTAssertEqual(result.count, 6)
        for (actual, expected) in zip(result, [6.0, 8, 10, 12, 14, 16]) {
            XCTAssertEqual(actual, expected, accuracy: 1e-12)
        }
        XCTAssertThrowsError(try NativeTypedGraph.interpolateIMU(a, b, mappedNS: epoch + 5, uncertaintyNS: 4,
                                                                  watermarkNS: epoch + 25, windowNS: 20,
                                                                  referenceClockID: 9))
        XCTAssertThrowsError(try NativeTypedGraph.interpolateIMU(a, b, mappedNS: epoch + 5, uncertaintyNS: 1,
                                                                  watermarkNS: epoch + 25, windowNS: 20,
                                                                  referenceClockID: 8))
    }

}
