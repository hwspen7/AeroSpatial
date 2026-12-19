# Controlled power-loss recovery evidence

This gate does not switch power, write a journal, or run recovery on original
evidence. It validates a separately recorded execution. Process termination
and synthetic corruption are useful software rehearsals, not power-cut
qualification. Keep the physical audit entry at 0 until this command passes
on genuine owner-approved evidence.

## Manual collection on disposable equipment only

Use an authorized lab operator, an independently powered witness instrument
and a spare test device and scratch store. Boot the device from a disposable
test image; disconnect ordinary drives, production accounts and real data.
Use the vendor-approved controlled power-off equipment and its locally
documented safe operating procedure. Never disconnect live wiring, improvise
a switch, override protections, or perform this on a daily-use computer.
The operator alone controls the power equipment; the recorder and verifier do
not provide any power-control commands. Observe and record the test device
firmware, storage model/identity, filesystem and instrument identity.

On isolated copies of the same deterministic synthetic camera input, first
record an uninterrupted baseline with the same candidate and durable
checkpoint settings. Drive the normal camera worker with `--checkpoint` and
record each externally observed durable acknowledgement and its transaction
digest on the independently powered witness recorder. For separate fresh
trial stores, use an instrumented build which pauses at the observed
before-commit, after-commit-before-ack and after-ack boundaries. Avoid a
shutdown or flush in the cut interval. Have the operator use the approved
power controller, observe the device actually unpowered, restore power and
remount the scratch store. Export the raw damaged journal/sidecar before
allowing reopen; run the normal recovery only on a clone of that image.
Re-read the preserved raw damage after recovery. If the cut did not hit a
verified boundary, the device did not reboot, or no damage was observed for
a trial, recollect rather than relabeling another run. Retain the independent
power and acknowledgement trace and the original export separately.

## Receipt and command

Store the following finite JSON inputs and the independent raw snapshots in a
private capture directory (no linked paths). The report uses exactly these
fields:

- `schema`: `aerospatial.power-loss-restart`; `source`: `instrument-export`;
  `commit`: exact Git SHA; `capture_id`: unique 32-character lowercase hex.
- `device`: `platform`, `firmware`, `storage`, `filesystem`, `instrument`.
- `trials`: one or more trials for each boundary (3–14 total). Each has a
  unique `trial` such as `cut-before`, `boundary`, `baseline` (ordered
  generation/digest pairs beginning at one, including the in-flight final
  transaction), `acknowledged` (last independently witnessed generation),
  `recovered` (same ordered generation and exact digest format),
  `damaged_before` and `damaged_after` (relative, distinct raw snapshots).
  Use SHA-256 over each deterministic canonical transaction record.
- Separate `instrument.json` is an array in trial order with each
  `trial`, `boundary`, `acknowledged`, `boot_before`, `boot_after`,
  `armed`, `unpowered`, `restored`, `mounted`. Use the independent
  instrument's common monotonic timebase in nanoseconds; do not compare
  clocks across reboot. Boot IDs must be observed and different.

The independent witness inspects the actual power and acknowledgement
records, both damage snapshots, exact candidate, and recovered history.
For the existing signer, the witness input configuration has schema
`aerospatial.device-kit-input/1`, profile `power-loss-restart`, source
`instrument-export`, and the same commit/capture ID. Its `inputs` maps
`report`, `instrument`, and `raw-<trial>` to objects containing a relative
`path` and a lowercase `sha256`. Point `raw-<trial>` at the corresponding
before snapshot; the gate independently requires identical after bytes.
The owner pins the witness key from a trusted out-of-band source, never
from the capture itself:

```sh
python -m aerospatial_tools.Devices.physical_attestation sign \
  --config reviewed-inputs.json --witness lab-reviewer \
  --private-key /private/lab-reviewer.pem --output witness-review.json
audit-gate power-loss-restart --report report.json --instrument instrument.json \
  --commit "$EXACT_CANDIDATE_SHA" --review witness-review.json \
  --trust-store /owner/pinned-witnesses.json
```

Run the gate from a source checkout using paths to the capture files. Only a
matching independently signed, owner-pinned physical receipt can exit 0.
`--rehearsal` accepts only `software-rehearsal` for check-path testing and
still exits 1 even when the software evidence is consistent.

Existing real process-kill/checkpoint recovery rehearsal (not a physical run):

```sh
audit-gate strict-tests --expected-count 19 ToolkitTests.Spatial.test_camera_checkpoint
audit-gate strict-tests --expected-count 4 ToolkitTests.Devices.test_power_loss_restart
```
