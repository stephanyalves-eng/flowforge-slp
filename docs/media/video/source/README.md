# Portfolio video: sources and rendering

Builds `../flowforge-slp-portfolio.mp4`, its subtitles (`.en.srt`, `.en.vtt`), the 1920x1080
thumbnail and `../flowforge-slp-portfolio.render.json` (cue timings and the narration source).

## Files

| File | Role |
|---|---|
| `narration.json` | Script: scenes and cues. One cue is one narration clip and one subtitle. `caption` overrides the subtitle text (for example "Signal & Structure"). |
| `build_video.py` | Checks the spoken figures against the study, builds the timeline from clip lengths, draws every frame (Pillow) and encodes with ffmpeg. |
| `narration/scene_<id>.mp3` + `.json` | One ElevenLabs take per scene with its character timestamps (current set: voice "Stephany's clone", `eleven_multilingual_v2`, speed 1.12). `voice.json` records the settings. Without a take, per-cue clips `narration/<cue id>.mp3` or a Windows draft voice are used. |
| `assets/sa-monogram-1024.png` | SA monogram rasterized, unmodified, from `assets/brand/sa-monogram-c2-forest.svg`. |
| `.cache/` | Decoded audio, draft voice clips and review stills (ignored by git). |

Visual inputs: the app captures in `docs/media/shots/` and the committed study in
`data/processed/study/`. The findings chart is drawn from `scenarios.csv`, not from an image.

## Requirements

- Python 3.11 or later with Pillow, numpy, pandas and imageio-ffmpeg (ffmpeg comes with imageio-ffmpeg).
- Fonts installed: IBM Plex Sans, IBM Plex Mono and Newsreader.
- Windows, for the draft voice only (System.Speech). Recorded clips work anywhere.

## Narration with ElevenLabs

Set the key in your own shell (it is read from the environment and never written to disk), then
generate the missing takes and render in one step:

```powershell
$env:ELEVENLABS_API_KEY = "<your key>"
python docs/media/video/source/build_video.py --elevenlabs-voice "Stephany's clone"
```

Each scene is read as one continuous take (endpoint `with-timestamps`), so the voice keeps its
natural rhythm across sentences; the character timestamps place each subtitle. Options:
`--elevenlabs-model` (default `eleven_multilingual_v2`), `--stability` (0.55), `--similarity`
(0.7, lower reproduces less of the source recording's noise) and `--speed` (1.12). Speaker boost
is off. Takes are requested as `mp3_44100_128` (higher bitrates need the Creator tier). Existing
takes are kept; delete `narration/scene_<id>.mp3` and `.json` to regenerate a scene. If a scene's
text in `narration.json` changes, the build stops until its take is regenerated.

## Rendering

```powershell
python docs/media/video/source/build_video.py              # video, subtitles, thumbnail
python docs/media/video/source/build_video.py --stills     # review frames in .cache/stills
python docs/media/video/source/build_video.py --no-captions # also a version without burned-in captions
```

Timing follows the takes: each scene adds 0.45 s before its take and 0.5 s after it (plus `hold`
where set), with 0.45 s crossfades and 30 ms fades at every audio edge. The narration is cleaned
with a high-pass at 80 Hz and a light non-local-means denoiser (ffmpeg `anlmdn`, which removes the
clone's microphone hiss in pauses) and normalized to −16 LUFS. The MP4 uses `+faststart` for web
playback. The render writes `*.partial.mp4` and then replaces the final file; close any player
that has the MP4 open first.

The draft voice (`--draft-voice "Microsoft Zira Desktop" --draft-rate 1`) is for checking timing
only and is not meant for publication.
