import Foundation
import XCTest
@testable import AeroSpatialCore

final class EnduranceResourceTraceTests: XCTestCase {
    private func disposableDirectory() throws -> URL {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
        addTeardownBlock { try FileManager.default.removeItem(at: folder) }
        return folder
    }

    private func sample(records: UInt64 = 100) throws -> EnduranceResourceSample {
        try .init(thermal: .nominal, batteryPercent: 61.5, charging: false,
                  residentBytes: 16 * 1024 * 1024, freeBytes: 1_000_000_000,
                  durableRecords: records)
    }

    func testJournalWritesExactPrivateEvidenceAndRefusesOverwrite() throws {
        let file = try disposableDirectory().appendingPathComponent("trace.jsonl")
        let trace = try EnduranceResourceTrace(at: file, source: .simulator)
        try trace.append(.start, elapsedNanoseconds: 1)
        try trace.append(.sample(try sample()), elapsedNanoseconds: 4)
        try trace.append(.background, elapsedNanoseconds: 5)
        try trace.append(.foreground, elapsedNanoseconds: 6)
        try trace.append(.sample(try sample(records: 112)), elapsedNanoseconds: 9)
        try trace.finish(elapsedNanoseconds: 10)
        let bytes = try Data(contentsOf: file)
        let rows = try bytes.split(separator: 10).map {
            try XCTUnwrap(JSONSerialization.jsonObject(with: Data($0)) as? [String: Any])
        }
        XCTAssertEqual(rows.count, 6)
        XCTAssertEqual(rows.compactMap { $0["time_ns"] as? String }, ["1", "4", "5", "6", "9", "10"])
        XCTAssertEqual(rows.compactMap { $0["event"] as? String },
                       ["start", "sample", "background", "foreground", "sample", "stop"])
        XCTAssertEqual(rows[4]["source"] as? String, "simulator")
        XCTAssertEqual(rows[4]["durable_records"] as? Int, 112)
        XCTAssertEqual(rows[4]["rss_mib"] as? Double, 16)
        XCTAssertEqual(rows[4]["free_bytes"] as? Int, 1_000_000_000)
        XCTAssertEqual(rows[4]["charging"] as? Bool, false)
        for row in rows {
            XCTAssertNil(row["physical_device"])
            XCTAssertNil(row["independent_review"])
            XCTAssertNil(row["fresh_resume"])
        }
        XCTAssertThrowsError(try EnduranceResourceTrace(at: file, source: .simulator))
        XCTAssertThrowsError(try trace.append(.foreground, elapsedNanoseconds: 11))
        XCTAssertEqual(try Data(contentsOf: file), bytes)
    }

    func testBadValuesClockRegressionCounterResetAndLimitFailWithoutNewRows() throws {
        let folder = try disposableDirectory()
        let file = folder.appendingPathComponent("trace.jsonl")
        let trace = try EnduranceResourceTrace(at: file, source: .simulator, maximumRows: 3)
        try trace.append(.start, elapsedNanoseconds: 1)
        try trace.append(.sample(try sample()), elapsedNanoseconds: 20)
        let bytes = try Data(contentsOf: file)
        XCTAssertThrowsError(try trace.append(.background, elapsedNanoseconds: 20))
        XCTAssertThrowsError(try trace.append(.sample(try sample(records: 99)), elapsedNanoseconds: 21))
        XCTAssertThrowsError(try EnduranceResourceSample(thermal: .fair, batteryPercent: .nan,
            charging: false, residentBytes: 16, freeBytes: 12, durableRecords: 1))
        XCTAssertThrowsError(try EnduranceResourceSample(thermal: .critical, batteryPercent: 99,
            charging: true, residentBytes: 0, freeBytes: 12, durableRecords: 1))
        XCTAssertEqual(try Data(contentsOf: file), bytes)
        try trace.finish(elapsedNanoseconds: 22)
        XCTAssertThrowsError(try trace.append(.foreground, elapsedNanoseconds: 23))
        XCTAssertThrowsError(try EnduranceResourceTrace(at: folder.appendingPathComponent("missing/trace"),
                                                         source: .simulator))
    }
}
