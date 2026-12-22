import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

/// The host serializes this operation with session creation and finalization.
public enum SessionRetention {
    public enum Failure: Error { case invalidLocation, stalePlan, invalidArchive, unsupportedDurability }
    enum Boundary { case beforeCopy, beforeRetire }
    fileprivate struct Entry: Equatable, Sendable {
        let name: String
        let date: Date
        let files: [String: FileStamp]
    }
    fileprivate struct FileStamp: Equatable, Sendable {
        let size: Int
        let modified: Date
        let identity: String
    }
    public struct Plan: Sendable {
        fileprivate let root: URL
        fileprivate let keep: Int
        fileprivate let entries: [Entry]
        public var names: [String] { entries.map(\.name) }
        public var bytes: Int { entries.flatMap { $0.files.values }.reduce(0) { $0 + $1.size } }
    }

    public static func preview(root: URL, keep: Int, protected: [URL]) throws -> Plan {
        guard keep >= 0, root.isFileURL else { throw Failure.invalidLocation }
        let root = root.standardizedFileURL
        if !FileManager.default.fileExists(atPath: root.path) { return Plan(root: root, keep: keep, entries: []) }
        try directory(root)
        // Foundation can return canonical child URL paths on Darwin (e.g.
        // /private/var) even when the host supplied the /var ancestor alias.
        // Resolve the parent path only after rejecting a symlink session root.
        let canonicalRoot = root.resolvingSymlinksInPath()
        let protectedPaths = Set(protected.map { $0.standardizedFileURL.resolvingSymlinksInPath().path })
        let entries = try FileManager.default.contentsOfDirectory(at: canonicalRoot, includingPropertiesForKeys: nil)
            .filter { sessionName($0.lastPathComponent) && !protectedPaths.contains($0.standardizedFileURL.path) }
            .compactMap { try inspect($0) }
            .sorted { $0.date == $1.date ? $0.name > $1.name : $0.date > $1.date }
        return Plan(root: canonicalRoot, keep: keep, entries: Array(entries.dropFirst(keep).reversed()))
    }

    @discardableResult
    public static func apply(_ plan: Plan, protected: [URL], backupFolder: URL? = nil) throws -> [URL] {
        try apply(plan, protected: protected, backupFolder: backupFolder, checkpoint: { _ in })
    }

    static func apply(_ plan: Plan, protected: [URL], backupFolder: URL? = nil,
                      checkpoint: (Boundary) throws -> Void) throws -> [URL] {
        guard !plan.entries.isEmpty,
              try preview(root: plan.root, keep: plan.keep, protected: protected).entries == plan.entries else {
            throw Failure.stalePlan
        }
        let fm = FileManager.default
        let backups = try backupLocation(root: plan.root, external: backupFolder)
        if !fm.fileExists(atPath: backups.path) {
            #if os(iOS)
            try fm.createDirectory(at: backups, withIntermediateDirectories: false,
                                   attributes: [.protectionKey: FileProtectionType.complete])
            var metadata = URLResourceValues()
            metadata.isExcludedFromBackup = true
            var localBackups = backups
            try localBackups.setResourceValues(metadata)
            #else
            try fm.createDirectory(at: backups, withIntermediateDirectories: false)
            #endif
        }
        try directory(backups)
        try syncDirectory(plan.root)
        var published: [URL] = []
        for entry in plan.entries {
            let source = plan.root.appendingPathComponent(entry.name)
            guard try inspect(source) == entry else { throw Failure.stalePlan }
            try checkpoint(.beforeCopy)
            let transaction = UUID().uuidString
            let stage = backups.appendingPathComponent(".staging-\(transaction)")
            let committed = backups.appendingPathComponent("\(entry.name)-\(transaction)")
            try fm.createDirectory(at: stage, withIntermediateDirectories: false)
            defer { try? fm.removeItem(at: stage) }
            for name in entry.files.keys.sorted() {
                let member = source.appendingPathComponent(name)
                let copy = stage.appendingPathComponent(name)
                try fm.copyItem(at: member, to: copy)
                let handle = try FileHandle(forWritingTo: copy)
                defer { try? handle.close() }
                try handle.synchronize()
            }
            try verify(stage, original: source, names: Array(entry.files.keys))
            try syncDirectory(stage)
            try fm.moveItem(at: stage, to: committed)
            try syncDirectory(backups)
            try checkpoint(.beforeRetire)
            guard try inspect(source) == entry else { throw Failure.stalePlan }
            try verify(committed, original: source, names: Array(entry.files.keys))
            // If interrupted after the move, the verified backup and the retired
            // original both survive. Restart never automatically deletes either.
            let retired = plan.root.appendingPathComponent(".retired-\(transaction)")
            try fm.moveItem(at: source, to: retired)
            try syncDirectory(plan.root)
            try fm.removeItem(at: retired)
            try syncDirectory(plan.root)
            published.append(committed)
        }
        return published
    }

    /// Restore the newest published backup without changing or consuming it.
    public static func restoreLatest(root: URL, backupFolder: URL? = nil) throws -> URL {
        let root = root.standardizedFileURL
        try directory(root)
        let backups = try backupLocation(root: root, external: backupFolder)
        try directory(backups)
        let fm = FileManager.default
        let candidates = try fm.contentsOfDirectory(at: backups, includingPropertiesForKeys: nil)
            .filter { url in
                let name = url.lastPathComponent
                return name.count == 81 && sessionName(String(name.prefix(44))) &&
                    name.dropFirst(44).first == "-" && UUID(uuidString: String(name.suffix(36))) != nil
            }
            .compactMap { url -> (URL, Entry)? in
                guard let entry = try inspect(url) else { return nil }
                return (url, entry)
            }
            .sorted { $0.1.date == $1.1.date ? $0.1.name > $1.1.name : $0.1.date > $1.1.date }
        guard let (backup, entry) = candidates.first else { throw Failure.invalidArchive }
        let stage = root.appendingPathComponent(".restore-\(UUID().uuidString)")
        let destination = root.appendingPathComponent("session-\(UUID().uuidString)")
        #if os(iOS)
        try fm.createDirectory(at: stage, withIntermediateDirectories: false,
                               attributes: [.protectionKey: FileProtectionType.complete])
        #else
        try fm.createDirectory(at: stage, withIntermediateDirectories: false)
        #endif
        defer { try? fm.removeItem(at: stage) }
        #if os(iOS)
        var privateStage = stage
        var metadata = URLResourceValues()
        metadata.isExcludedFromBackup = true
        try privateStage.setResourceValues(metadata)
        #endif
        for name in entry.files.keys.sorted() {
            let output = stage.appendingPathComponent(name)
            try fm.copyItem(at: backup.appendingPathComponent(name), to: output)
            let handle = try FileHandle(forWritingTo: output)
            defer { try? handle.close() }
            try handle.synchronize()
        }
        guard try inspect(backup) == entry else { throw Failure.stalePlan }
        try verify(stage, original: backup, names: Array(entry.files.keys))
        try syncDirectory(stage)
        try fm.moveItem(at: stage, to: destination)
        try syncDirectory(root)
        return destination.appendingPathComponent("flight.jsonl")
    }

    private static func backupLocation(root: URL, external: URL?) throws -> URL {
        guard let external else { return root.appendingPathComponent("VerifiedBackups", isDirectory: true) }
        guard external.isFileURL else { throw Failure.invalidLocation }
        try directory(external)
        let chosen = external.standardizedFileURL.resolvingSymlinksInPath()
        let source = root.standardizedFileURL.resolvingSymlinksInPath()
        guard chosen.path != source.path, !chosen.path.hasPrefix(source.path + "/") else {
            throw Failure.invalidLocation
        }
        return chosen
    }

    private static func verify(_ copy: URL, original: URL, names: [String]) throws {
        let fm = FileManager.default
        try directory(copy)
        for name in names {
            let lhs = original.appendingPathComponent(name)
            let rhs = copy.appendingPathComponent(name)
            _ = try stamp(rhs)
            guard fm.contentsEqual(atPath: lhs.path, andPath: rhs.path) else { throw Failure.invalidArchive }
        }
        let validation = fm.temporaryDirectory.appendingPathComponent(".validation-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: validation) }
        _ = try SessionArchive.export(directory: copy, to: validation)
        guard fm.contentsEqual(atPath: validation.path, andPath: copy.appendingPathComponent("flight.jsonl").path)
        else { throw Failure.invalidArchive }
        try fm.removeItem(at: validation)
    }

    private static func sessionName(_ value: String) -> Bool {
        value.hasPrefix("session-") && UUID(uuidString: String(value.dropFirst(8))) != nil
    }

    private static func inspect(_ url: URL) throws -> Entry? {
        try directory(url)
        let fm = FileManager.default
        let names = try fm.contentsOfDirectory(atPath: url.path)
        // Incomplete and unrecognized directories are held for manual recovery.
        guard names.contains("flight.jsonl") else { return nil }
        var entries: [String: FileStamp] = [:]
        for name in names {
            guard name == "flight.jsonl" || name.range(of: #"^segment-[0-9]{8}\.bin$"#,
                    options: .regularExpression) != nil ||
                    (name.hasPrefix("shared-") && name.hasSuffix(".jsonl") &&
                    UUID(uuidString: String(name.dropFirst(7).dropLast(6))) != nil) else { return nil }
            entries[name] = try stamp(url.appendingPathComponent(name))
        }
        return Entry(name: url.lastPathComponent, date: entries["flight.jsonl"]!.modified, files: entries)
    }

    private static func stamp(_ url: URL) throws -> FileStamp {
        let v = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey,
                                                   .fileSizeKey, .contentModificationDateKey])
        guard v.isSymbolicLink == false, v.isRegularFile == true,
              let size = v.fileSize, let date = v.contentModificationDate else { throw Failure.invalidLocation }
        let attrs = try FileManager.default.attributesOfItem(atPath: url.path)
        guard let inode = attrs[.systemFileNumber], let fs = attrs[.systemNumber] else { throw Failure.invalidLocation }
        return FileStamp(size: size, modified: date, identity: "\(fs):\(inode)")
    }

    private static func directory(_ url: URL) throws {
        let v = try url.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
        guard v.isDirectory == true, v.isSymbolicLink == false else { throw Failure.invalidLocation }
    }

    private static func syncDirectory(_ url: URL) throws {
        #if canImport(Darwin) || canImport(Glibc)
        let fd = open(url.path, O_RDONLY | O_DIRECTORY)
        guard fd >= 0 else { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
        defer { _ = close(fd) }
        guard fsync(fd) == 0 else { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
        #else
        throw Failure.unsupportedDurability
        #endif
    }
}
