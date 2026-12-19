# Native SDK target support

This table covers the packaged CPU SDK. Each supported target must have both
ABI generations, a native loading log for each archive, and matching SHA-256
digests. It does not claim public availability or acceleration certification.

| Operating system | Architecture | Packaged CPU SDK | Runtime scope |
| --- | --- | --- | --- |
| Linux | x86-64 | Supported | glibc 2.35 floor; see the runtime dependency audit |
| Windows | x86-64 | Supported | Native hosted Windows load; clean-machine validation is separate |
| macOS | Apple silicon | Supported | macOS 27, deployment floor 27.0; exact tested patch and build are recorded |
| All other combinations | All other architectures | Unsupported | Includes Intel Mac, Windows Arm, and Linux Arm |
| iOS, Android, and other systems | Any | Unsupported for packaged desktop SDK | App builds, source builds, and simulator results do not certify a desktop SDK |

All accelerator-specific binary combinations are unsupported by this contract.
Bindings are qualified separately by the distributed language matrix, not
inferred from the SDK operating system row.

From the repository root, download the three SDK release evidence artifacts from
one successful SDK asset run into a dedicated directory, retaining their
original artifact directory names. Then run:

```sh
python -m aerospatial_tools.Validation.audit_gate supported-targets evidence \
  --legacy-revision "$LEGACY_COMMIT" --current-revision "$CANDIDATE_COMMIT"
```

Success is exit 0 and JSON with `status: passed`, three verified targets and
six verified archives. Keep the GitHub run URL alongside the receipt: the
verifier checks the received files and logs, while GitHub identifies their
producer. Unrelated files, an extra or missing target, unsupported native
machine code, or a log for other bytes causes a nonzero exit.
