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


## Phase 5 status - automatic story making (built, first run pending)
render-video now starts with a `story` job: it takes a blueprint, hooks and reference narration from the vault repo
(Alpha2244/craftee-reference-vault, only blueprints + transcripts are fetched), asks Gemini (OpenRouter as backup) for a
story, validates it and writes script.txt, story.json, meta.json (title, caption, hashtags, SEO, yellow-caption words) and a
generated shots.py. Needs the repo secret GEMINI_API_KEY (and optionally OPENROUTER_API_KEY, VAULT_TOKEN if the vault goes private).
Run it: Actions -> render-video -> generate_story = true. Use generate_story = false to render a hand-made video like test10.
Supported sets today: flower shop, classroom (2 desks), street. More sets = more entries in tools/story_to_shots.py.
A frame QA step (tools/qa_frames.py) flags runs of empty frames (blocked camera).

## Phase 6 status - scheduling and upload (built, everything OFF)
config/automation.json holds every switch (all false, dry_run true). Workflows scheduled-generate and publish-queue have their
cron lines commented out. tools/publish.py (Instagram Reels, TikTok) is untested against the real APIs. Turn on only after one
real video has been approved and one manual post has been checked.


## Update: any location, any object, 70 s cap
- Locations: the story may use ready-made sets (flower shop, classroom, street) AND any number of new ones. For each new
  location the story generator writes a recipe (room or outdoor, size, mood, floor, walls, props with regions). rbx/spec_world.py
  builds it from blocks. 45 prop kinds are built in (table, tree, house, safe, pit, campfire, car...). Anything else becomes a
  "custom prop" made of boxes/cylinders/spheres, or a plain block of the asked color. Tested in real Blender: gold room, backyard
  with pit and house, bakery, night forest; 93 random broken recipes built with 0 failures.
- Characters: any colors / hair / face style, and a scale (0.4 tiny to 2.5 giant).
- Cameras: solved per shot inside the set, kept clear of props (position AND line of sight).
- Length: videos are 50-70 s (default 65). The generator asks again if the script is too long, trims as a last resort, and
  the voice step fails if the narration is over 72 s.
- Limits: everything is made of blocks in the Roblox style. Organic or very detailed things (a dragon, a real face on a poster)
  become simple block approximations. Characters are the kit's blocky characters; new body shapes are not supported yet.


## Update: long stories (staged writing)
The story is now written in stages: one call plans the cast, places, objects, acts and SEO; then each act is written by its own
call with a word budget (about 45 words per act-chunk x 6 acts for a 65 s video). A call that returns too few shots, too many words
or a shot longer than 9 words is asked again; long shots are split as a last resort. Camera variety is enforced (a third of the
shots are medium/wide, no wall of close-ups, orbit/drift/crash mixed in, hook shot always a crash zoom). The run now FAILS
with a clear message instead of rendering a short sample video when the model returns nothing usable or a story under ~75% of
the wanted length. Optional music: put one royalty-free track in engine/music/.


## Update: every emotion, gesture and look (verified)
The generator reads the kit's real vocabulary from its source: 30 emotions, 21 gestures, 13 hair styles, 7 face styles, 4 accessories
(glasses, beard, collar), sleeves and shirt patterns. Words the model invents ("sad", "clap") are mapped to the nearest real one.
New per-shot fields: face2 (the emotion changes near the end of a shot) and reactions (other characters' emotions).
Mouth animation is skipped on emotions that need a visible mouth (scream, yawn, cry, gasp...).
Safety nets: every shot is built twice if needed (full, then a simple version); 1-2 word shots are merged (too short to draw);
each render slice checks and repairs its own frames. Tested in real Blender: 332 look/emotion/gesture combinations, a 43-shot
stress test with random and invalid values, a worker slice with uneven voice timing: 0 failures.


## Update: objects the kit does not have (how an object name gets resolved)
Order used for every object name in a story: built-in prop (45 kinds) -> saved designed object (engine/library/props/*.json) ->
ready-made CC0 model (engine/models/**, see engine/models/README.md) -> plain colored block.
New objects are DESIGNED automatically: a focused model call writes a recipe of boxes/cylinders/spheres (with 3 worked examples),
the recipe is sanity-checked (part count, size) and asked again if poor, then saved to engine/library/props so the next video
reuses it; the workflow commits new designs back to the repo. Models are imported (glb/gltf/obj/fbx), scaled to a believable
height and stood on the floor. Roblox Creator Store assets are NOT used (no clear permission to use them outside Roblox).


## Update: locations and camera work (after the "no camera motion, no location change" test run)
- Camera: 7 new moves (pull, truck, crane_down, crane_up, low_push, whip, dutch) next to push/crash/orbit/drift/track; stronger push and orbit,
  more shake on panic/scream shots. A quota keeps the mix (no move above ~22%, 10 different moves per video) and shot sizes (ecu..ws) balanced.
- Locations: the plan needs 5-7 different places; each act must change place; no more than 5 shots in a row in one place; a spreader cuts
  to other places if the model stays put. Outdoor places get a backdrop (city, suburb, park) with buildings, road, cars, street lamps;
  rooms get ceiling lights, wainscot, pictures, a door, windows; places can carry a lettered sign (e.g. GOLD BANK).
- Fixed: rotations of props were passed in radians to a function that takes degrees (roofs, tents, logs, side-wall furniture).
