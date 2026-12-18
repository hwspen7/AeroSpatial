# Controlled SDK publication request

Install the publication workflow on the authorized development branch first
and wait for the exact prospective source commit to complete Foundation,
iPhone simulator, DJI compilation and all platform packaging jobs. Package
artifacts are release inputs, not publication evidence.

Prepare one new commit whose only changed path is
`.github/sdk-publication-request.json`. Its parent must be the reviewed source
commit. This file intentionally does not ship as an executable example. Its
JSON schema is:

- `schema`: `aerospatial.sdk-publication-request/1`.
- `candidate`: the lowercase forty-digit source commit ID.
- `prerelease`: a JSON boolean; true requests prereleases, false requests
  formal releases.
- `runs`: exactly `foundation`, `simulator`, `dji`, and `packaging`, each
  containing the distinct positive GitHub Actions run ID.
- `tags`: `old` and `new` names exactly as packaged. No existing release,
  draft or ref may use either name.
- `platforms`: exactly `ubuntu-latest`, `windows-latest`, and `macos-latest`.
  Every value supplies `architecture` (`x86_64` or `arm64`), positive
  `artifact_id`, lowercase `zip_sha256` from GitHub's artifact API, and
  `old` and `new` digest records. Each digest record has exactly
  `manifest_sha256`, `archive_sha256`, and `library_sha256`, populated from
  reviewed packaging outputs. Do not include the `sha256:` prefix in the
  JSON digest values.

The publication workflow runs only from that single-path, unforced push to
the authorized development branch in the canonical repository. Preflight
has a read-only token and the publishing job repeats preflight before using
its contents-write token. Both releases are staged as drafts with verified
assets before they are published. GitHub mutating calls are individually
atomic, not one transaction: if the job fails after creating a ref or draft,
the retained objects require review. The workflow does not delete or clobber
them on retry. Do not reuse a partially attempted request as verification.

Check the three post-publication jobs and their downloadable JSON reports.
A publishing receipt, draft, or green local package is insufficient for
download validation. If repository or organization policy denies the job's
write token, leave the requested state unverified; do not request or obtain
someone else's credential.
