# Install, upgrade and roll back the desktop SDK

Use a new app-owned directory on a local filesystem for the SDK store.
Application databases, preferences and user projects belong in a separate
directory. The store is not a package manager for shared system files.
The account managing the store must also own its parent directory; do not
share write access with other accounts or in-process untrusted plugins.

From the source checkout, with the Python version described in the README,
run the commands below. Replace capitalized tokens with actual paths or
values. The four asset pins come from independently approved release
metadata. The assets directory contains the host-specific SDK archive and
its release manifest. The old-header probe directory must contain the
independently built native `legacy_sdk_runtime` executable; see the release
workflow for how to build it against pinned old headers.

```text
python Scripts/Distribution/sdk-install.py STORE init
python Scripts/Distribution/sdk-install.py STORE install original OLD_ASSETS --asset OLD_TAG OLD_REVISION OLD_MANIFEST_SHA ABI_MINOR --probe-dir PROBES
python Scripts/Distribution/sdk-install.py STORE activate original --probe-dir PROBES
python Scripts/Distribution/sdk-install.py STORE resolve
python Scripts/Distribution/sdk-install.py STORE install upgrade NEW_ASSETS --asset NEW_TAG NEW_REVISION NEW_MANIFEST_SHA ABI_MINOR --probe-dir PROBES
python Scripts/Distribution/sdk-install.py STORE activate upgrade --probe-dir PROBES
python Scripts/Distribution/sdk-install.py STORE rollback --probe-dir PROBES
python Scripts/Distribution/sdk-install.py STORE verify --probe-dir PROBES
```

The installer snapshots and validates the pinned files, extracts into a
private same-store directory, and runs native ABI checks before keeping a
generation. Installing does not select it. Activation and rollback load the
selected **exact** native library and run the independent client before
atomically replacing a small selection record. If validation or loader checks
fail, the old selection remains. Only one operation at a time may take the
store lock. A concurrent operation fails with a diagnostic; retry after the
other operation finishes.

At application startup, use the absolute library returned by `resolve`, not
a global search path. An already running process does not switch libraries.
Restart or drain all process instances before removing a generation. Keep
verified installations immutable. The installer does not manage application
data migrations, roll back a customer database, or make guarantees about
network filesystems or power loss. Before any app-specific schema migration,
follow the independent backup and restore policy for that app.

To uninstall both generations after stopping the application:

```text
python Scripts/Distribution/sdk-install.py STORE deactivate --confirm
python Scripts/Distribution/sdk-install.py STORE remove upgrade --confirm
python Scripts/Distribution/sdk-install.py STORE remove original --confirm
```

The active and rollback generations cannot be removed directly. Removal only
operates on a verified generation in an explicitly initialized store; it
leaves the store metadata and external application files untouched.

For a clean-store, real two-generation acceptance run:

```text
python Scripts/Distribution/qualify-sdk-lifecycle.py OLD_ASSETS NEW_ASSETS PROBES --old OLD_TAG OLD_REVISION OLD_MANIFEST_SHA OLD_ABI_MINOR --new NEW_TAG NEW_REVISION NEW_MANIFEST_SHA NEW_ABI_MINOR
```

The command exits zero only after the original third-party client has loaded
both released-format native libraries; a byte-damaged upgrade has been
rejected without changing the old selection; rollback has loaded the original
again; both generation directories have been removed; and the external
application-data sentinel has kept its bytes. Inspect the JSON evidence from
each supported runner separately.
