# Scheduled offline inference

Use `aerospatial_tools.accelerator_scheduler.ScheduledONNXRunner` where the
video evidence pipeline accepts a model runner. Its default preference is
CUDA GPU, Qualcomm HTP NPU, then OpenCV CPU. Pass `preference=('cpu',)`
for a CPU-only deployment or omit CPU from the list for strict accelerated
execution. The explicit host and device workspace sizes govern admission,
not a hardware-wide memory limit. A provider can be unavailable or decline
model placement before launch; once it runs, a failure, missing execution
evidence, nonfinite or oversized result, parity mismatch, or deadline
miss aborts the request without replacing it with a CPU result.

Install the runtime variant suitable for the device. CUDA needs an ONNX
Runtime package and compatible physical driver. Qualcomm requires the QNN
package with its HTP runtime and a compatible fixed-shape model. The
adapter requires runtime profiling of node execution and checks results
against the actual CPU model within fixed tolerances. The optional CUDA
arena limit is not a whole-device memory cap. Core ML modes that allow CPU
execution are not used to attest Apple Neural Engine placement. Independent
accelerator, timing, power and thermal measurements must be collected using
the device acceptance workflow. No synthetic profile qualifies hardware.

See the official
[ONNX Runtime profiling and fallback API](https://onnxruntime.ai/docs/api/python/api_summary.html)
and [Qualcomm HTP provider options](https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html).
