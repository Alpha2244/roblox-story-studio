# Phases (one at a time; do not start the next until the gate passes)

## Phase 0 – Put the repo on GitHub (you, 5 min)
1. GitHub → New repository → `roblox-story-studio` → **Private** (recommended).
2. Upload everything from this folder (drag the files in the web UI, or `git push`).
3. If private: GitHub → Settings → Developer settings → fine-grained token with read access to this
   repo; in Kaggle notebook → Add-ons → Secrets → add `GH_TOKEN`.
**Gate:** the repo shows `engine/`, `scripts/`, `kaggle/`, `README.md`, `PHASES.md`.

## Phase 1 – Kaggle environment + GPU check (10 min)
1. Kaggle → New Notebook → File → Import notebook → `kaggle/roblox_studio.ipynb`.
2. Settings: Accelerator = GPU (T4 x2 or P100), Internet = On.
3. Edit `REPO`, run the Phase 1 cells.
**Gate:** `GPU devices: {'CUDA': [...]}` and `PASS` with a frame time. If FAIL → send me the output.

## Phase 2 – Cycles look test (20 min)
1. Run the Phase 2 cells: renders 3 preview shots of the shipped `sneeze_teleport`.
2. Compare with your reference screenshots (colors, shadows, faces readable).
3. If too dark/bright: set `RBX_EXPOSURE` (e.g. 0.3). If noisy: `RBX_CYCLES_SAMPLES=32`.
**Gate:** looks right AND seconds per frame is known (target: under 3 s at 1080x1920).

## Phase 3 – 10-second test video (we write it together)
Script (~40 words) → voice → word timings → `engine/videos/test10/shots.py` with **3 locations**
(e.g. town street, classroom, flower shop), 3 characters, ~9 shots, crash zoom + whip + reaction
close-up, SFX on every hit. Preview every shot before spending render time.
**Gate:** contact sheet of all shots reads clearly (faces visible, nothing blocking the lens).

## Phase 4 – Render + finish + QA
`scripts/render_full.sh test10` → frames → voice + SFX + music + captions → `out/final.mp4`.
**Gate:** you watch it with sound. Fix bad shots by re-rendering only those ids.

## Phase 5 – Make it automatic
One notebook run: idea → script → your Kaggle TTS voice → whisper timings → shots → render → mp4.
Swap ElevenLabs for your own voice step. Add Kaggle "Save & Run All" so it runs unattended.

## Phase 6 – Full-length videos and speed (60–90 s)
Measure s/frame from Phase 2. Options if too slow: 720p render + upscale, lower samples, split shots
over two Kaggle accounts/sessions, or GitHub Actions matrix workers (CPU only, slower, ToS limits).

## Measured on Kaggle T4 x2 (Cycles, 1080x1920, one still incl. scene build)
CPU denoise 22.9s | no denoise 4.4s | GPU denoise 5.3s | 12 samples+GPU denoise+no blur 4.3s | same at 67% 2.8s
OptiX is NOT usable on Kaggle (denoiser fails) -> CUDA only. GPU denoise is now the default.

## Chosen look (Phase 2 result)
Render: Cycles CUDA, 24 samples, GPU denoise (accurate), pixel filter 1.0, motion blur on. ~2.4 s/frame at 1080x1920 on T4 x2.
Finish: sharpen + contrast 1.15 + saturation 1.3 + gamma 0.95 (ffmpeg, before captions). Switch off: RBX_LOOK=off.

## Phase 3 status
`engine/videos/test10/` is written: script.txt (36 words, ~8.5-9 s), shots.py (9 shots: flower shop, classroom, street),
placeholder timing. NOT yet run in Blender. Run the Phase 3 cells (3a preview, 3b voice), fix whatever fails.
