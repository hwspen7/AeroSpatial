# Acceptance thresholds

## Architecture support registry

The acceptance set is **Linux x86_64, Windows x86_64, and Darwin arm64**. Source: the three exact platform package jobs in [run 50403937313](https://github.com/hwspen7/AeroSpatial/actions/runs/50403937313) and their platform-specific archives and native runtime reports. A runner label or cross-compiler does not establish support. Every other binary target is unsupported without separate evidence.

For each pair require **two** generation archives, two matching manifests, and **one** native comparison report binding both archives. These quantities follow from the comparison mandated in the existing [acceptance criteria](../../acceptance-criteria.md). Coverage is exact: zero missing, extra, duplicate or failed target pairs. Each report must bind archive and manifest SHA-256, revision, target and native loader result. No evidence threshold is selected from results of this implementation.

## Supported macOS line

The supported desktop SDK target is **macOS Golden Gate 27 on Apple silicon**. The minimum deployment target is **27.0**. That choice follows the editor's approved move to the current stable macOS line, not a change made to satisfy a test. [Apple's release list](https://support.apple.com/en-us/100100) identifies 27.3 as the current stable patch as of December 18, 2026; the deployment floor is the start of the supported major line. Releases older than 27 and Intel Macs are outside the support contract. The iOS deployment target is unchanged.

The qualified package must declare exactly 27.0.0 and use the arm64 Darwin slice. The lowest-runtime test accepts only a 27.0.x arm64 host and records its exact version and build. Tests on other patches, including the latest stable patch, are reported separately. Neither the linker setting nor tests on a newer patch prove operation on the floor. Before making a current-patch claim, record a real native run at that exact patch. Future major releases require a separate policy update and fresh validation.
