# Native SDK release assets

The SDK release-assets workflow checks out the exact candidate commit and
the fixed legacy SDK revision. It builds each install tree on Linux, Windows,
and macOS, then probes the packaged and freshly extracted binaries with the
same client compiled against the legacy headers. A successful packaging run
produces **release inputs**, not a release.

Each platform's artifact contains separate `old/` and `new/` directories.
Each directory contains one platform-named archive and one independently
pinnable JSON manifest. Save the manifest SHA-256 emitted in `old-input.json`
and `new-input.json` before uploading. Use the old and new tags recorded in
the manifests, pointing those tags to the exact corresponding Git revisions.
Upload each archive/manifest pair unchanged to the matching release or
prerelease. Keep the pinned manifest SHA-256 for each host in release records
separate from the downloadable manifests.

After publication, run the same workflow with the exact candidate checkout,
both published tags, and all six independently recorded manifest digests.
The verification job resolves each tag to its expected Git commit, requires
an actual non-draft released asset, downloads its bytes, and checks its size
and digest before extraction. It checks the native library digest before
loading it and runs both real ABI probes and the real legacy client. The
report must say `published-github-release` on every host. Check the workflow
logs as well as each uploaded `published-matrix.json`. A local or CI-only
result cannot be used for the released-artifact gate.

The equivalent commands, after building both real SDK installs and the
legacy client, are:

```sh
python Scripts/Validation/qualify-sdk-release.py bundle OLD_INSTALL OLD_ASSETS OLD_TAG OLD_REVISION 4
python Scripts/Validation/qualify-sdk-release.py bundle NEW_INSTALL NEW_ASSETS NEW_TAG NEW_REVISION 6
python Scripts/Validation/qualify-sdk-release.py local OLD_ASSETS NEW_ASSETS LEGACY_BIN \
  --old OLD_TAG OLD_REVISION OLD_MANIFEST_SHA256 4 \
  --new NEW_TAG NEW_REVISION NEW_MANIFEST_SHA256 6
python Scripts/Validation/qualify-sdk-release.py published OWNER/REPOSITORY LEGACY_BIN \
  --old OLD_TAG OLD_REVISION OLD_MANIFEST_SHA256 4 \
  --new NEW_TAG NEW_REVISION NEW_MANIFEST_SHA256 6
```

Use only trusted builds and separately reviewed digests. A matching digest
binds bytes; it does not make arbitrary native libraries safe to load. The
workflow only reads repository contents; publishing is a separate operation
with release-write authorization. A workflow dispatched from a repository
without the workflow on its default branch may be unavailable; the direct
command can be run on each supported host without altering branch history.

The formal tags for these ABI packages are `native-sdk-1.4.0` and
`native-sdk-1.6.0`. Bundles and manifests also pin the complete Git revision,
so a later package for the same tag can never silently replace a published one.
The request explicitly selects formal release or prerelease visibility; this
packaging job has no write permission to tags or releases.

Linux release bundles are built and tested on Ubuntu 22.04 with GCC 11,
rather than on a moving latest image. The release gate reads actual ELF
symbol-version dependencies before executing the library and after
extracting downloads. It rejects requirements above glibc 2.35,
GLIBCXX 3.4.29 or CXXABI 1.3.13. Linux verification requires binutils.
This baseline states the runtime requirement; it does not claim that
unrelated distributions, architectures or SDK features were tested.

Linux C-facing shared libraries carry a statically linked GNU C++ runtime
and export only the SDK's C symbols. This removes the host libstdc++
dependency without relaxing the existing version checks. The standard
shared unwinder remains in use. Each archive includes the [GCC runtime
notices](../Legal/GCC_RUNTIME_EXCEPTION.txt) and the toolchain copyright,
and the public-download gate checks those notices and the actual ELF.

Track GNU runtime fixes when refreshing the compiler image: because the
runtime is embedded, adjusting the host's dynamic libstdc++ does not update
an already built SDK package.
