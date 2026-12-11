# Roblox Story Studio (Kaggle GPU edition)

Roblox-style 3D story shorts (9:16) built from code in Blender: blocky characters with
expressive faces, sets, fast camera moves, SFX, music and one-word captions.

- `engine/` = the Roblox Story Kit engine. Characters, acting, sets and camera code are **unchanged**.
- Two small additions so it runs free on a **Kaggle GPU**:
  1. `RBX_ENGINE=CYCLES` renders with Cycles on CUDA instead of EEVEE (EEVEE needs OpenGL, which
     Kaggle containers usually lack). Default (unset) = original EEVEE, so it still works on a PC.
  2. `RBX_EXPOSURE=0.2` nudges brightness while tuning the Cycles look.
- `kaggle/roblox_studio.ipynb` = the notebook; `scripts/` = install, GPU check, render helpers.

## Honest status
- Not yet tested on a real Kaggle GPU. **Phase 1 and 2 in PHASES.md are exactly that test.**
- Characters, rigs, acting, sets, camera moves, timing and edit are identical to the original kit.
- Lighting is the same lights and materials, but Cycles computes them differently from EEVEE,
  so expect small differences (softer shadows) that Phase 2 tunes.

## Start
Read `PHASES.md` and do **Phase 0** only. Then continue one phase at a time.

## Notes
- Keep API keys in `.env` / Kaggle Secrets, never in the repo (`.gitignore` already skips `.env`).
- The engine comes from the free "Roblox Story Kit" skill (Flashloop Twins). Check its terms
  before making this repo public; a private repo is the safe default.
- Stories must be original: your own characters, sets and plots.
- The kit's default music is a downloaded copyrighted track. Use music you have rights to.

## Automatic stories, scheduling, upload
See PHASES.md (Phase 5 and 6). Secrets used by the workflows: GEMINI_API_KEY, OPENROUTER_API_KEY (backup), ELEVENLABS_API_KEY,
ELEVEN_VOICE_ID, VAULT_TOKEN (only if the vault repo is private), IG_USER_ID, IG_ACCESS_TOKEN, TIKTOK_ACCESS_TOKEN.
