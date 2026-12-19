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
