# ADR-0015: Recorded-channel analysis and accessible data inputs

- Status: Accepted for implementation under the user's 2026-10-21 request.
- Release is subject to numerical and browser verification, not this document.

The recorded-channel workspace has two clearly visible tasks: channel analysis
(no decoder, no BER/CRC) and file-transfer experiments (real modulation,
reception, CRC and byte reconstruction). The existing proxy-network editor is
an advanced link, not another hidden drawer or a replacement for either task.

Analysis is a bounded, read-only native adapter, outside ns-3 execution. It uses
the installed immutable recording and the same reference replay kernel. It
does not create Runs, packets, MAC events, or simulated geographic positions.
No scientific Python dependency is added to the server. One analysis at a time,
with timeout and input/output budgets, protects the main service. Resource
integrity is checked before analysis. Export contains parameters and provenance;
raw hashes do not occupy the normal UI.

At native channel snapshot times, restore phase and delay drift using the pinned
official unpack conventions: PCHIP phase, 10% zero delay buffers, cubic delay
interpolation, and the constant-resampling phase ramp. Plot a bounded selection
of snapshots; label all statistics as belonging to those sampled snapshots.
The delay origin is the recording reference plus the unpack buffer, never a
measured propagation time or distance. Compare numerical rows against official
unpack at the native snapshot rate before release. Display binning must not
change numerical metrics. Normalized amplitude is not calibrated transmission
loss or SPL. Zero-energy data have unavailable, not invented, delay metrics.

Optional built-in tone and chirp probes generate nominal-band passband signals
automatically for replay, without payload decoding. Their output is waveform
distortion analysis, not successful data delivery. Finite-duration tapering and
the declared nominal band are disclosed; there is no arbitrary waveform upload.

File inputs remain immutable opaque bytes (ADR-0014). Add direct UTF-8 text and
a small built-in raster example through the identical upload/framing path.
Only byte-verified received text and PNG/JPEG/BMP images may be previewed;
never render HTML/SVG, execute files, fill gaps with original bytes, or label
corrupted partial bytes as a recovered image. Reassembly and downloads keep
their original integrity gates. No FEC, ARQ, or transmit-frame changes here.

Receiver repair must preserve old v1/v2 definitions. A separately versioned v3
candidate may retain weak training-estimated taps during sparse updates rather
than zeroing them. It uses received samples, public training and receiver
decisions only, never true CIR or transmitted payload. Keep v1/v2 numerical
regressions; evaluate v3 with static falsification controls and the real four-CIR
file case. Do not select v3 as the normal default unless full-file evidence
supports that decision. Improved BER alone does not close the reception issue.
