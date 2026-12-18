# Acceptance status

Frozen baseline: `a74f420b74968b249f8f7e9ebe27ddd7a14f70a7`.
States: 0 = acceptance evidence absent or failed; 1 = acceptance verified on
the candidate. For each state change append actual command output, commit
and CI/artifact links. For each unsuccessful approach log the attempted
command, actual failure and cause; describe the required external input
where applicable. A prior run is not the required clean-candidate rerun.

| Item | State | Evidence or external input |
|---|---:|---|
| Original engine and runtime regression | 0 | Full candidate rerun required. |
| Session retention and recovery | 0 | Full explicit execution, backup and failure-path gate required. |
| Production capture synchronization | 0 | Production ingress and deterministic timing acceptance required. |
| Typed host modules and graph authoring | 0 | Full candidate rerun required. |
| Unified hard resource budget | 0 | Unified pressure and hard limit gate required. |
| Accelerator scheduling and observation | 0 | Cross-backend dispatch and fixture gates required. |
| Online relocalization and map merging | 0 | Live transition and atomic merge gate required. |
| Distributed SDK binary compatibility | 0 | Release/prerelease asset identities and matrix required. |
| Studio and independent trajectory alignment | 0 | Target-log ingress and independent alignment gate required. |
| Device software and binary gate interface | 0 | Production entry point and binary gate fixtures required. |
| Descriptive naming | 0 | Tree search and separate commit required. |
| Clean checkout and CI | 0 | Fresh checkout, logs and exact source CI required. |
| DJI encoded video and passive telemetry | 0 | Connect stationary device and record three real reconnects. |
| Independent trajectory truth | 0 | Connect real capture device and independent survey instrument. |
| NVIDIA and Apple accelerators | 0 | Connect physical devices; collect real accelerator, power and thermal traces. |
| AirPods attitude and reconnect | 0 | Connect physical headset; supply independent attitude and listening evidence. |
| Passive stationary camera orientation | 0 | Connect stationary passive camera and independent angle reference. |
| iPhone endurance and durable recovery | 0 | Connect test iPhone; run battery-powered endurance and test-record recovery. |

## Session retention and recovery evidence

Commit: `c01c28366e7aff98dbf9f1cfac986a2f620dac1b`.
The acceptance state is 0 pending exact cross-platform and simulator results.
The default preview left the source untouched. All removals in tests were
performed on disposable fixtures and required an explicit session, proof of
the exact committed snapshot, and a newly created encrypted backup.

Before implementation, `python -m unittest ToolkitTests.DeveloperContracts.test_camera_retirement -v`
reported:

```text
Ran 4 tests in 8.372s
FAILED (failures=4)
error: unrecognized arguments: --delete-session state --confirm-delete
```

After implementation, the six retirement tests and combined retention,
checkpoint and migration/recovery regressions produced:

```text
Ran 6 tests in 16.023s
OK
Ran 38 tests in 57.868s
OK
```

The full Python suite, native CTest, Swift, independent regression audit and
Studio browser checks produced:

```text
Ran 338 tests in 90.127s
OK
100% tests passed out of 41
Executed 153 tests, with 0 failures (0 unexpected)
{"passed": 50, "failed": 0}
Ran 5 tests in 20.473s
OK
```

Exact remote executions: [Foundation](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996214),
[iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996202),
[DJI compilation](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996217).

The exact Foundation candidate failed before unit tests on
`python Scripts/check-layout.py`:

```text
ERROR: Overcrowded folder: ToolkitTests/DeveloperContracts has 13 files (limit 12)
```

The first local layout check used the unstaged file set. The correction moves
the retirement tests into the existing storage suite and adjusts the exact
invocation. The file limit and all test assertions are unchanged.

The Windows test reached the actual deny-sharing deletion path and reported:

```text
[WinError 32] The process cannot access the file because it is being used by another process.
```

Rollback did not close the legacy reader's Windows file handle. The updated
test requires the first denial to preserve the source and backup, also checks
the still-open handle after rollback on Windows, closes the handle explicitly,
then verifies a fresh successful backup and retirement. The implementation
maps the OS sharing failure to a precise busy error.
