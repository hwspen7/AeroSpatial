# Design decisions

## Architecture support contract

**Problem.** A source build, simulation, or hosted runner label alone cannot prove that a packaged SDK is usable on that platform. Third-party hosts need to know which packages have executable evidence.

**Options.** Declare the platforms supported by the compiler and add targets as requests arrive; or list exact platform and architecture pairs from packages with two-generation native runtime reports bound to the same archive and manifest digests.

**Decision.** Require the evidence-bound allowlist. Every unlisted pair is unsupported. Existing filenames, manifest fields, and release check remain available; the support check adds a required evidence guard. Scope OS versions and optional bindings separately. A metadata deployment minimum proves the linker floor, while a native runtime report proves only the tested OS.

**Tradeoff.** The unselected compiler-based model would offer preview targets sooner but silently expand the commitment to unbuilt packages and untested runtimes. The selected model requires an actual hosted log and artifact pair to add a target.

**Verification.** Rebuild both SDK generations in the three existing hosted package lanes. Match platform manifests, archive bytes, and runtime report for each lane; refuse missing, extra, duplicate, mismatched and failing entries. A public matrix repeats checks on the downloaded bytes.
