# SDK signing and verification

A release owner can run **SDK release assets** on the canonical development
branch with **sign_bundles** enabled. Use the approved source checkout. This
builds and verifies both SDK generations and then signs the exact archive and
manifest for each supported platform with GitHub Artifact Attestations. The
signing job requests OIDC and attestation permissions only. It never creates a
release, creates a tag, or uploads to GitHub Releases. A pull request build
cannot run the signing job.

Download each exact archive and manifest from that same Actions run and its
matching `sdk-*.sigstore.json` from the signing artifact. Release owners attach
all three files for the relevant ABI and target when they choose to publish.
Use the manifest pins from this exact run. An older unsigned archive cannot
substitute for the signed bytes.

The trust root is distributed by Sigstore/GitHub, independent of these packages.
Use an up-to-date GitHub CLI and download the current root separately via
`gh attestation trusted-root`, following [GitHub's offline verification instructions](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/verify-attestations-offline).
Do not accept a trust root from an archive or its release uploader.

```sh
python -m aerospatial_tools.Validation.audit_gate signed-release evidence signed \
  --legacy-revision "$LEGACY_COMMIT" --current-revision "$CANDIDATE_COMMIT" \
  --trusted-root /path/to/independently-retrieved-trusted-root.jsonl
```

Successful verification reports six verified archives and their signed
manifests. The pinned policy requires GitHub's OIDC issuer, the named repository
and hosted signer workflow, the canonical source ref, the exact workflow commit,
and SLSA build provenance. Both generations are built by that workflow; their
independent source-revision pins are in the signed manifests. A missing
signature, digest mismatch, or signer mismatch rejects before loading any
downloaded binaries. Signatures alone do not establish native compatibility.

After manual publication, run the anonymous-download matrix in one command:

```sh
python Scripts/Distribution/resume-sdk-public-matrix.py target-support-receipt.json
```

Use the target-support receipt from the same signing run. The command first
checks anonymous release visibility. HTTP 404 returns exit 22 before any
dispatch or asset download. The read-only workflow runs on the published
candidate tag and independently refuses a different commit, unsigned content,
and a mismatched manifest or archive digest.
