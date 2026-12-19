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
Every SDK archive on Linux, macOS, and Windows also includes
`share/licenses/aerospatial/LICENSE`, copied from the exact packaged source
revision as Git blob bytes. The release manifest records the notice path and
SHA-256. Preparation, publication preflight and downloaded-asset verification
reject missing notices and byte differences, even if the archive and manifest
have been rehashed. The Linux compiler-runtime notices remain a separate check.


Track GNU runtime fixes when refreshing the compiler image: because the
runtime is embedded, adjusting the host's dynamic libstdc++ does not update
an already built SDK package.

## Canonical prerelease and verification-only resume

Use an exact, completed publication-request manifest with
`"prerelease": true` and `"publication_path": "draft-prerelease"` to select
the separate normal GitHub Releases API flow. It uses the same workflow job's
built-in GitHub token with `contents: write`. It does not modify rules,
switch actors, change the pinned tags or target commits, or issue an
alternate write after a denial. The server enforces repository rules and
permissions for both draft creation and publication. The job checks both
sets of uploaded assets before publishing either release. If interrupted,
it can reuse only a draft whose exact request binding, target, visibility
and existing asset byte digests match. It does not delete or replace
partially published or unrelated objects.

The permission evidence artifact records the authenticated read-side repo
settings and any visible branch/tag rule names, the path and outcome of
a refused write, applicable permissions reported by GitHub, and its bounded,
redacted JSON explanation. A failed metadata request does not mean that
protection is absent. When a target changes workflow files relative to the
default branch, [GitHub documents](https://docs.github.com/en/rest/releases/releases#create-a-release)
that an Actions token cannot be granted the required Workflows write scope.
Setting Contents write or choosing prerelease visibility does not grant that
scope. A visible default-branch workflow comparison is diagnostic; only the
server's actual operation response identifies its refusal.

If the controlled job is denied, the repository owner can use the
[repository Releases page](https://github.com/hwspen7/AeroSpatial/releases)
to publish the two pinned prereleases with their verified per-platform
archive and manifest pairs, targeting the exact requested commits. Do not
publish unverified or rebuilt assets. Resume the read-only three-platform
public-download matrix with this command, replacing the placeholder with the
immutable publication-request commit:

```sh
gh workflow run sdk-publication.yml --repo hwspen7/AeroSpatial --ref refactor/organized-source-layout -f request_sha=REQUEST_COMMIT
```

Before any result is accepted, every matrix leg requires both public
prereleases, correct published visibility, exact tag revision, downloaded
manifest/archive/native-library digests and the same real old-header client.
An absent release returns an error before binary loading. The resume workflow
has no release-write job. It runs only the current canonical workflow source
and resolves the requested commit as JSON data after proving ancestry and
that the commit changed only the reviewed manifest.
