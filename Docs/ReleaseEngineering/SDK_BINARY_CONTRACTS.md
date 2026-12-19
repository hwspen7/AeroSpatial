# Installed SDK binary contracts

The SDK's public ABI is the C interface. The C++ static engine is a
separate build-time integration option: it is not an exported shared-library
ABI. The explicit symbol lists distinguish historical and current headers.
The packaging build constrains native exports from the old pinned source
without rewriting its Git revision, and repeats the exact list check on
each extracted archive. Private C++ symbols, anonymous exports and
forwarded or extra Windows symbols are rejected.

## Windows fresh-host qualification

The x86_64 MSVC SDK libraries use the static C/C++ runtime. Their manifests
record an inspected PE import policy; external VC redistributable, MinGW
runtime, unknown, and delayed external dependencies are rejected. The SDK
does not require installing Visual Studio or a VC redist dependency.

Use a fresh supported Windows x86_64 VM with no Visual Studio or VC
redistributable. Record the VM image identity and Windows build. Copy the
exact archived SDK bytes, the expected hashes, and the checked standalone
`sdk_windows_loader.exe` from the matching CI artifact to the VM. Extract
the archives, then run the following separately for each exact installed
DLL; substitute the minor and SHA from the reviewed, pinned manifest:

```powershell
.\sdk_windows_loader.exe "C:\private\current\bin\aerospatial_sdk.dll" EXPECTED_SHA256 6 --require-clean
.\sdk_windows_loader.exe "C:\private\legacy\bin\aerospatial_sdk.dll" EXPECTED_SHA256 4 --require-clean
```

The standalone loader checks the binary digest, tests the actual legacy
graph API through the Windows loader, and refuses detected build tools or
redistributable entries in clean mode. Keep proof from the exact VM with
the artifact record. The private Windows build job uses `--hosted` and
labels that result as a developer image; its success, PE metadata, and
cross-compilation do not establish execution on a fresh machine.

## Language contract on the archived installation

The release matrix verifies each extracted archive against the pinned
manifest and then loads the exact hashed library, never a source-tree or
statically linked substitute. The old-header C consumer and the Python
binding exercise both libraries. An independently compiled current C
consumer and a native Swift FFI consumer exercise the current library's
host callback, exact integral timestamps above 2^53, current versus
historical graph results, actual runtime profiling, and calibrated IMU
interpolation with no writes on rejected inputs. The two compiled consumers
check the loader's module identity as well as the enclosing digest check.

The supported Linux x86_64 and macOS arm64 SDKs require the native Swift
consumer; a missing Swift compiler fails qualification. Windows x86_64
has C, Python, and the old-header client in this matrix; Windows Swift is
outside the supported installed SDK contract. Native host execution is
required for each target independently. A private build/download matrix
qualifies only those exact artifacts; it is not a public release test.

To rerun the current consumer matrix from one extracted, reviewed archive:

```text
python Scripts/qualify-sdk-abi.py --pinned-install-tree 6 SDK_SHA256 SDK_PREFIX --legacy-probe-dir LEGACY_PROBE_DIRECTORY --installed-languages
```

For a hosted native test, dispatch **SDK release assets** without public
release inputs. Its separate clean Windows Server Core job consumes the
same-run packaging artifact, mounts only the standalone probe and
independently hash-checked DLLs read-only, and requires the real Windows
container loader output. It records the Server Core registry digest, OS
build, verifier digest and both exact archive and DLL hashes. An
unavailable Windows Docker daemon or incompatible container host produces
a failed job and no clean-host pass. The container test covers Windows
Server Core, not a separate Windows desktop installation.
