# Consolidated restoration specification

## Principles
Local-only by default; non-destructive source preservation; approved processing plans instead of arbitrary generated code; actual recorded detail before inpainting; explicit opt-in to generative changes; no face invention by default; original cadence, aspect ratio and sound synchronization; preserve high precision, grain and original colors wherever possible. Offer before/after, defect masks and change reports. OpenFX for frame processing, offline jobs for frame-rate or geometry changes, Fairlight for audio, MCP for project automation. Separate prompt planning from deterministic render execution.

## Format profiles
* Super 8, Regular 8: gate weave, exposure flicker, color fading, dust, scratches, emulsion tears, missing frames, grain preservation. Original film cadence (do not assume 18 fps).
* VHS, VHS-C, S-VHS, Video8, Hi8, Betamax: field order, native versus telecine cadence, horizontal timing, tracking, head switching, tape dropouts, luma/chroma noise, chroma shift and bleed, rainbow/dot crawl where applicable, ghosting, audio defects. NTSC/PAL/SECAM metadata; native interlaced footage preferably 59.94p/50p for a progressive viewing master. Preserve an unmodified interlaced capture.
* Digital8/MiniDV: block damage, decoding errors, missing frames, field order and cadence; no RF analog signal processing on native digital material.
* Film-on-tape: distinguish repeated/blended fields and recover film cadence when possible; apply film repairs afterward. Do not double-deinterlace.
* Related 16mm/35mm film profiles can reuse film engine after calibration.

## Feature matrix (status of delivered v0.1)
| Capability | Status | Intended implementation |
|---|---|---|
| Native Windows OFX filter and HTTP frame round trip | Source only, not compiled or host tested | OFX SDK; float32 frame bridge |
| Prompt, profile, strength, dust mask | Source + tested backend | Inspector controls, validated plans |
| Dust and basic noise/color controls | Tested on synthetic frames | OpenCV conservative filters |
| Film scratches, tear and emulsion repair | Planned | Temporal alignment, mask detection, ProPainter; DART monochrome optional |
| Gate weave, flicker, warping | Planned | Robust motion/exposure estimation; Resolve effects when appropriate |
| Deinterlacing | Offline FFmpeg implementation | bwdif; QTGMC example (untested); neural alternative evaluation |
| Cadence detection/inverse telecine | Planned | Field analysis; clip-level export |
| Analog timing, tracking, line jitter | Planned | TAPE, Swin-UNet, signal-domain methods |
| Chroma bleed and noise | Basic filters only | Add chroma shift estimation and inverse correction; cross-color filtering |
| Tape dropouts, head switching, ghosting | Planned | Field-aware masks, multi-capture restoration, temporal inpainting |
| RF ingestion and dropout metadata | Planned | vhs-decode and VapourSynth Analog; requires raw RF captures |
| Multi-capture fusion | Basic aligned single-frame CLI | Whole-clip registration, motion/field-aware fusion, robust quality weights |
| Audio hiss/hum/declick | Offline FFmpeg implementation | Fairlight; add DeepFilterNet, wow/flutter, dropout detection, sync QA |
| ComfyUI | Standalone workflow submitter (untested live) | Registered workflows, model assets, frame/mask exchange, results |
| Local LLM | Separate LM Studio JSON planner (untested live) | Explicit reviewed plan applied in plugin, Ollama adapter, vision analysis |
| Facial enhancement, colorization and upscaling | Planned; opt-in | Real-ESRGAN, CodeFormer, model-specific video workflows; archive original |
| Temporal windows and shot processing | Planned | OFX getFramesNeeded, shot bounds, CPU/GPU queue, offline frame cache |
| Persistent cache and color management | Planned | EXR float/half, SQLite, provenance, OCIO/Resolve transforms |
| GPU scheduling | Planned | VRAM budgets, sequential model loading, tiled inference, cancellation |
| Resolve MCP and Neat Video | Planned integration; manually usable now | Project markers, timelines, grade/preset operations only where API allows; don't assume arbitrary third-party OFX parameter access |
| Installer and model manager | Planned | Reproducible native builds, third-party license audit, signed package optional |

## Processing sequence
1. Ingest and preserve original scans/captures. Analyze format, signal type, cadence, color range, aspect and damage; verify automated classifications.
2. Optional RF decoding / multiple capture registration and reconstruction. Address signal-domain defects prior to conversion where available. Re-capture with appropriate playback hardware and time-base correction when possible; software cannot recover all lost signal.
3. Film path: stabilization and exposure normalization; masks and localized restoration using neighboring frames within a shot. Tape path: timing/dropout correction at field level where needed; identify native fields versus film transfers; deinterlace or inverse telecine, then chroma and residual artifact repair.
4. Shared: temporal inpainting only where recorded detail cannot be recovered; conservative color correction; Neat Video after damage repairs (or light preliminary NR if required); optional AI enhancement; final grade in Resolve.
5. Offline audio repair and A/V sync validation; compare original and result; export lossless restoration master and separate viewing copies. Keep a defect/repair/provenance manifest and original material.

## Integration resources (not bundled)
- OpenFX: https://github.com/AcademySoftwareFoundation/openfx and https://openfx.readthedocs.io/en/main/Reference/ofxImageClip.html
- LM Studio: https://lmstudio.ai/docs/developer/openai-compat/structured-output
- ComfyUI: https://github.com/comfyanonymous/ComfyUI
- QTGMC/VapourSynth: https://github.com/Jaded-Encoding-Thaumaturgy/vs-jetpack
- TAPE: https://github.com/miccunifi/TAPE
- Analog-video-restoration: https://github.com/miccunifi/analog-video-restoration
- vhs-decode: https://github.com/oyvindln/vhs-decode
- VapourSynth Analog: https://github.com/JustinTArthur/vapoursynth-analog
- DART: https://github.com/TytanMikJas/DART-Degradation-Aware-Recurrent-Transformer (monochrome only per project documentation)
- ProPainter: https://github.com/sczhou/ProPainter (review research/noncommercial terms)
- Real-ESRGAN: https://github.com/xinntao/Real-ESRGAN
- DeepFilterNet: https://github.com/Rikorose/DeepFilterNet
- FFmpeg: https://ffmpeg.org/
All upstream code, weights, dependency versions and licensing must be checked separately before packaging; no third-party weights included.

## Acceptance gates
A. Build native bundle on Windows; test Resolve Studio and Fusion filter enumeration, CPU RGBA32F transport, negative row stride, render window, failures, cancellation and frame identity on synthetic image.
B. Test real Super 8, VHS and Video8 samples against unprocessed references; verify no accidental changes to undamaged pixels, natural grain/texture, identity, color range, fields, frame count, timestamps and sound sync.
C. Integrate deterministic local LLM plans and temporal engine, then validate shot boundaries and repeatability, persistent cache keys and approved workflows.
D. Integrate specialized film/tape models separately; record quality, hallucinations, VRAM use and processing performance on A4500. Never promise restoration of absent recorded data.
E. Add model manager, license verification, offline ingestion, MCP/Fairlight automation, package installer and rollback.
