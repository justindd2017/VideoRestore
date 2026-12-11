# VideoRestore — v1.0 target development candidate

Prompt-driven, local restoration for DaVinci Resolve / Fusion on Windows x64.
Target workstation: RTX A4500 desktop (20 GB VRAM), 128 GB RAM. Keep Resolve Studio and Neat Video in the workflow. No cloud service is required. **This is source code, not a compiled or host-tested OFX bundle.** Use duplicate test projects and retain original captures.

## What is included

* C++17 OFX filter source, CMake build and Windows PowerShell scripts. The filter sends tightly packed little-endian RGBA float32 frames over loopback HTTP, receives a same-sized result, and offers a prompt, profile, strength and dust mask view. It intentionally declares no temporal or tile access yet. Render errors return failure rather than silently substituting original frames.
* Local Python backend with limited keyword-based planning (not free-form LLM interpretation), conservative isolated-speck repair, chroma median filtering, mild edge-aware chroma smoothing, conservative gray-world color balance, bilateral luma filtering, sharpening, strength blending, dust masks, bounded RAM cache, and request validation. Chroma smoothing is **not** true inverse chroma-bleed recovery. Dust detection can mistake real fine detail for specks. Use low strength and inspect.
* Optional, separate LM Studio structured plan generator; plans are JSON for review, not yet wired into the OFX render endpoint. A user-selected ComfyUI API workflow submission utility is included; no automatic frame upload, workflow selection, output download or model install yet.
* FFmpeg clip tools: bob deinterlacing (`bwdif`), lossless FFV1/MKV output and standalone WAV audio cleanup (hum, declick, hiss). Optional QTGMC VapourSynth example, not tested in this environment. Deinterlace only native interlaced video; inverse telecine and film-transfer cadence detection are not implemented.
* Three-or-more aligned single-frame capture median merge CLI. Requires identical geometry, temporal alignment and float32 .npy inputs; alignment is not implemented. Does not perform whole-clip fusion.
* Nine automated backend tests, passed in the authoring environment. No model benchmark, Windows build, GPU test or Resolve/Fusion execution has been performed.

## Windows installation (development)

1. Install Python 3.11 or 3.12, Git, CMake and Visual Studio 2022 with Desktop development with C++ and Windows SDK. FFmpeg is optional for clip utilities.
2. From PowerShell in this directory run `powershell -ExecutionPolicy Bypass -File .\start_backend.ps1`. This creates a venv and installs dependencies from PyPI. Server listens only on `127.0.0.1:8765`. Keep this terminal open while using the filter. `Invoke-RestMethod http://127.0.0.1:8765/health` checks readiness.
3. In another terminal clone the official SDK: `git clone https://github.com/AcademySoftwareFoundation/openfx.git`. Record the checked-out commit for reproducible builds. Run `powershell -ExecutionPolicy Bypass -File .\build_ofx.ps1 -OfxSdk .\openfx`.
4. After a successful compile, close Resolve. Copy `dist\UniversalRestore.ofx.bundle` to `C:\Program Files\Common Files\OFX\Plugins\` (administrator permission may be needed). Restart Resolve. Look for Universal Restore (prototype) in the Local AI Restoration group; host availability is unverified. Remove the bundle to uninstall.
5. On a duplicate clip, start with `Remove dust` and profile `super8`, strength 0.25. For tape try `Reduce chroma noise` with `vhs` or `video8`. The profile currently labels the plan and does not automatically change algorithms. `auto` does not detect the format yet. The supported prompt vocabulary is dust, chroma noise, chroma bleed, color balance, luma noise, sharpen. Unsupported recognized requests fail by default; the parser cannot reliably interpret every free-form instruction, so use explicit operation names. Test mask output before accepting dust removal.

### Color and render constraints

The prototype assumes full-resolution, normalized display-referred RGB with opaque alpha. It keeps original alpha and does not edit nonopaque or out-of-range pixels, but is not a full color-managed pipeline. Use an appropriate Resolve color-space conversion before/after if needed; do not feed log, scene-linear, HDR, fielded or premultiplied content without validating a suitable conversion. Host color space, proxy scaling, render abort responsiveness, clip boundaries, fielding and cache invalidation need integration testing. Backend HTTP calls are synchronous and can block during a frame render. The current frame cache is RAM-only and bounded to 128 MiB; no persistent EXR cache yet. The server has no authentication; do not expose it beyond loopback. Avoid running multiple GPU-heavy engines concurrently.

## Offline tools

Use the venv interpreter, e.g. `.\.venv\Scripts\python.exe backend\clip_tools.py deinterlace source.mkv restored.mkv --parity tff`. Verify correct field order first. NTSC 29.97i becomes 59.94p, PAL 25i becomes 50p; output cadence may depend on source timestamps. Original audio is stream-copied where possible. Do not use this for progressive or telecined material without proper analysis. Keep original file and verify A/V sync, color range and pixel aspect ratio.

Audio example: `.\.venv\Scripts\python.exe backend\clip_tools.py audio source.mkv clean.wav --hum 60 --declick --hiss`. Import WAV into Fairlight and compare with original. Filters are optional and not restoration guarantees.

LM Studio: enable the local server (default port 1234), load a supported tool/JSON-capable model, then run `.\.venv\Scripts\python.exe backend\llm_plan.py "Reduce chroma noise" --profile video8 --model YOUR_LOADED_MODEL_ID`. Review output; the frame endpoint currently uses only its rule planner. This utility is not live-tested with LM Studio.

ComfyUI: start a local instance, export a trusted workflow in API format and run `.\.venv\Scripts\python.exe backend\comfy_submit.py workflow_api.json`. It returns a job submission response, not restored frames. Custom nodes execute code on your computer, so only install trusted nodes. Not live-tested.

Aligned capture merge: `python backend/merge_captures.py merged.npy capture1.npy capture2.npy capture3.npy` using already registered RGBA arrays. Original alpha comes from the first input.

## Tests

`python -m pip install -r backend/requirements.txt pytest httpx` then `python -m pytest -q tests`.

## Project scope and integration status

See ROADMAP.md for all requested restoration capabilities and the intended next development steps. References are implementation resources, not a claim that those third-party models are bundled or supported yet.

## v0.2 development
See [reviewed local LLM plans](docs/v0.2.md). This branch adds explicit plan approval, Ollama and LM Studio adapters, and profile suggestions. Previous baseline instructions still apply except the plan token can now be used in the OFX prompt.

## Cumulative development candidate
See [v1.0 integration notes](docs/v1.0.md) and the version-specific documents in `docs/`. The baseline above describes v0.1; additional modules include offline temporal repair, film/tape model runners, capture fusion, audio and Resolve scripting, GPU admission, batch reports, and installer/presets. These are source implementations, not a validated release. The newly added tests have not yet been run on the target hardware. Keep original recordings.

## 1.1 release candidate
See [Windows package and host validation](docs/v1.1.md). The native OFX filter adds opt-in three-frame temporal dust repair; the unified ZIP installer includes Python 3.12 dependency wheels. Actual Resolve/Fusion and GPU compatibility remains unverified. CI validates before promotion and publication as a prerelease.
