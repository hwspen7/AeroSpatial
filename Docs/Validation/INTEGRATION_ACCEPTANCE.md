# Integration acceptance and remaining evidence

The source is a **portable software foundation**, not an aircraft-certified flight controller. A passing simulated test is never substituted for a real AirPods/iPhone/Mavic Air 2 acceptance test.

| Original finding | Implementation and test | Acceptance status |
| --- | --- | --- |
| Global bus payload budget | `BusBudget`, `test_bus_resources`, `test_bus_budget_race` | Software verified; allocator overhead excluded |
| Leased payload retention | Reference-counted budget reclamation, lease overwrite test | Software verified |
| Subscription shutdown | `ASBUS_CLOSED`, parent destroy/drain test | Software verified; destruction cannot race with raw parent pointer calls |
| Global publish index lock | Cached publisher handles, indexed/fast benchmarks | Software verified |
| Subscription allocation failures | Three deterministic injected failure points, handle cleanup, repaired active-subscriber reporting | Software verified |
| Sustained concurrent overload | Four writers and concurrent reader, bounded memory, sanitizer suite, configurable soak count | Short/medium soak verified; 24-hour hardware soak pending |
| Disparate clock domains | Explicit affine `ClockBridge` and `MultimodalTimeline` | Portable verified; real capture-clock calibration pending |
| Clock uncertainty | `ClockUncertainty`, uncertainty-aware join gating | Explicit bounds verified; no automatic end-to-end estimation yet |
| Observation versus actuation | Observation bus remains separate from command authorization | Architecture verified; flight control intentionally absent |
| Protocol evolution | Strict opt-in bus metadata version 2, legacy version 1 parsing, reject lossy downgrade | Portable verified; third-party format negotiation pending |
| Initial sequence gaps | Audit bounds initial missing count, does not fabricate unseen prior events | Software verified subject to subscription cursor semantics |
| Loss provenance | Separate upstream, subscriber, deliberate sampling, source rejection counters | Offline verified; full live-adapter accounting pending |
| Realistic workloads | Payload- and subscriber-configurable native benchmarks, CI smoke gate | Portable verified; device measurements pending |
| Video stream | `EncodedFrame`/`VideoIngress`, codec and clock-domain validation, bounded C++ video topic | Synthetic encoded frames verified; DJI decoded/encoded video ingress pending |
| Swift payload serialization | Compact 44-byte CRC-checked native head record with Python parity, legacy JSON preserved | Portable verified; mobile throughput profiling pending |
| Segmented durable recording | Native-backed Swift segment writer and Python reader/recovery; CRC, rotation and capacity tests | CRC-framed archive is now authoritative for app recording; export tested; device recovery pending |
| Spatial memory association | Source-checked observation/frame matching with timestamp uncertainty | Offline verified; real video/map localization pending |
| Physical AirPods and aircraft | Hardware checklist in `HARDWARE_TEST_PLAN.md` | **Not tested; iPhone, Mac and actual aircraft required** |
| Directory depth | Source directories kept shallow; only required C header/Python package nesting | Verified |
| Long-running observability | Bounded online latency histogram, memory and drop thresholds, native multi-producer stress | Offline verified; independent device endurance pending |

## Required hardware evidence

The standalone iOS collector was retired. Run only passive, authorized experiments using an independent host or instrument. The evidence gates remain unchanged. Record device identities, clock provenance, sensor rates, physical reconnection, resource use and durable recovery. Software replay is not physical qualification. See the [physical device runbook](../DeviceAcceptance/physical-acceptance-runbook.md).

## Architectural boundaries

- The transport is an in-process mutex-synchronized bus; it is **not hard real-time**, lock-free or exactly-once delivery.
- Accepted publication means only native memory acceptance, not persistence or actuator execution.
- Global budget accounts live payload bytes, not allocator internals and metadata. Configure headroom for replacement messages.
- Native leases cannot be freed concurrently with their use; clients must release them promptly.
- Video and spatial associations do not infer a photographed object's geographic location without camera calibration and depth evidence.
- The event journal uses crash-recoverable CRC-framed segments and refuses to erase old data automatically when retention is full.
