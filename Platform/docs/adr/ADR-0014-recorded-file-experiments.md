# ADR-0014: Independent recorded-channel file experiments

- Status: Accepted for implementation under the user's 2026-10-20 authorization;
  release remains gated by verification. Not a performance acceptance statement.
- Baseline: ed1a4dd. Main 4182/8012 service is not changed.

## Product and execution

C retains an independent file-transfer workbench. A/B and existing C v4/v5
remain available, not silently migrated. A new authored v6 extends v4's directed
two-endpoint replay with immutable file bytes and explicit segmentation.
File bytes are opaque data, never executed, decompressed, or rendered as HTML.
An empty file is rejected. Upload bounds are service budgets, not UWA limits.
Each file packet goes through the existing INPUT_READY, Tx, CIR, Rx and CRC chain.
ns-3 remains the sole time authority. No Python physical simulation or per-frame
subprocess is added. No ACK/retry, FEC, fabricated reverse link, or hidden CIR loop.

The file frame v1 is little-endian: magic CFT1 (4), index (u32), count (u32),
valid data length (u32), total file size (u64), SHA256 identifier (32 raw bytes),
followed by fixed-size data area with zero tail padding. The existing waveform
CRC covers header and data. One frame is generated each planning cycle, exactly
the frozen frame count cycles. Planning uses the full fixed frame size, including
header, padding, PHY CRC and modulation/training overhead. The fixed modeled
flight reference is disclosed, not inferred from layout or labeled measured.

The receiver exports CRC-accepted delivered bytes, not sender truth. Backend
reassembly checks the received headers, rejects conflicts/duplicates with
different content, reports gaps and computes the reconstructed SHA256. A complete
download is offered only after exact file-size and hash agreement. Bit truth is
used only after decoding for evaluation. No decision is unavailable BER.

## Batch, noise, and storage

Extend the existing single-owner sequential queue to a bounded batch (up to
eight C resources). This supersedes only ADR-0013's one/two-member admission
limit. Each member has its own immutable definition and result. Compatibility
is checked for all members before admission; partial execution failure does not
erase other results. Cancellation affects queued members only. Restart marks
unfinished members interrupted. Freeze byte content, segmentation, modem,
receiver implementation, recording, offset, modeled delay, noise realization
and scaling; runtime IDs do not seed scientific randomness.

Recommended noise means an explicit official correspondence and compatibility
check, not calibrated field SNR or synchronized original noise. A missing
realization blocks the recommended-noise choice; never fall back. Impulsive
noise is not assigned a finite-variance theoretical SNR. Same receiver noise is
added once. Preserve current pinned offline generation; selecting a model is
not sufficient to invent missing installed samples.

File batches use the existing durable group owner. Legacy standalone run storage
is unchanged in this increment; this is not a migration of historical experiments.
Historical in-memory results already lost cannot be reconstructed by this change.
Recovered bytes stay in bounded terminal result artifacts, never Trace matrices.

## Delivery order and gates

1. File framing/reassembly and bounds; synthetic no-noise byte-perfect control.
2. Formal Worker v6, real-CIR outcomes including negative results.
3. Immutable file assets, channel/noise recommendation and bounded batch API.
4. Independent light-theme UI, upload/preflight/run/result/download/reopen.
5. C receiver diagnostics and channel analysis; full existing regressions.

Blue's previous CRC failures are not accepted as receiver validation. Separate
replay equivalence, receiver performance, and transport completion. No fitting
gain/phase/time to truth to claim production success. External waveform upload,
arbitrary receiver code execution, universal ABC canvas and cross-carrier waveform
comparison are outside this file-transfer increment; their interfaces remain
future work, not empty enabled controls.

## Receiver v2 increment 2026-10-21

User authorized receiver-performance repair after the real file failed without
added noise. Keep the OSDM transmitted frame, CIR, noise and ns-3 timeline
unchanged. An additive `osdm.receiver_version` (1 or 2) selects the receive
implementation. Absent means v1, preserving old definitions and exact reruns.
File workbench requests explicitly select v2 or the v1 comparison; ordinary
A/B/C editors retain their prior receiver. Unsupported versions fail loading.

V2 estimates per-block frequency from the late 3/8 of received CP, interpolates
the angular frequency and integrates phase; it then uses training-selected
causal FIR support and 12 decision-directed regularized LS updates per block.
The support threshold is 4% of training peak, capped at 64 taps; equalization
floor is max(known generated-noise/symbol power, 0.001 mean estimated H power),
and LS diagonal loading is 0.0001 of the decided block autocorrelation at zero.
These constants belong to the implementation version, not claims of universal
optimality. Training FIR may represent delay within CP; no transmit payload,
true CIR, CRC-selected candidate, future recording coefficient, or sender-file
byte enters adaptation. Noise-power knowledge is inherited from v1.

V2 is bounded to trained OSDM, 8 <= CP <= K <= 1024. CP frequency ambiguity is
plus/minus fs/(2K); full wideband Doppler resampling, interspersed pilots, FEC
and ARQ are not implemented. Decision-directed error propagation and intra-block
channel variation remain limitations; real-CIR regression must retain failures
and degradation, not only successful Blue examples. Missing/truncated/no-energy
or unlocked receptions cannot deliver bytes. Legacy v1 code is unchanged.

## Receive diagnostics and history, user authorization 2026-10-21

Keep complete download and application delivery gates unchanged. Add a separate
non-causal terminal `file_decisions` projection containing actual hard-decided
bytes even when CRC failed. No raw byte arrays enter Trace. Only the single-link
file workload captures these bounded values. File position in this diagnostic
uses simulated transmission order and frozen segmentation, explicitly NOT an
in-band recovered header or successful delivery. No-decision gaps are marked;
an exported diagnostic byte container uses zero placeholders plus a mandatory
coverage manifest, never original bytes. Old runs without this projection do
not invent failed-frame bytes and instead request a rerun. Safe text/raster
comparison labels damaged content, invalid UTF-8 and unrenderable images.
This extends ADR-0015's preview restriction only for this separate diagnostic;
it never labels corrupted content a recovered file. Original uploads remain
opaque, never executable or rendered HTML/SVG.

History has a paginated, filterable standalone tab. Deletion is reversible
record trash, prohibited for active/unarchived work. Shared input, CIR, noise,
definitions and other experiments are not removed. Restoring preserves exact
frozen inputs, results and idempotency keys. No new simulation scheduler.

## Receiver v4 candidate, 2026-10-21

The explicit v4 is a receiver-only candidate on the unchanged legacy OSDM frame:
CP coarse frequency compensation, weak-training-path retention, training-anchored
regularized FIR updates and local smoothed phase updates. All thresholds belong
to this version. It does not implement the protected in-block pilot, wideband
resampling or soft turbo decoder of the referenced literature; do not claim it
does. Source bytes, true CIR and CRC selection are excluded from its input.
Old v1/v2/v3 numerical behavior is preserved. Only isolated verification can
enable v4 through an explicit candidate gate; the product default remains v2
unless full-file/multi-start reception evidence passes. Failure is retained.
The independent SC-QPSK RLS-DFE/phase-loop prototype is offline reference work,
not a new public modem or a claimed performance result.
