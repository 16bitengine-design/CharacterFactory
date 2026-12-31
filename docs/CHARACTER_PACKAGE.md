# Character package contract

Each character has a stable directory:

```text
characters/<character_id>/
  character.json
  design/{concept,turnaround,approved}/
  model/{source,textures}/
  rig/{body,face,profiles}/
  animation/{locomotion,gestures,expressions,interactions}/
  audio/{visemes}/
  exports/{glb,fbx,blend}/
  validation/report.json
```

## Identity
- `character_id` never changes when a design is revised.
- Store approved visual references and an identity lock.
- Never silently alter proportions, colours, markings, appendages, or signature features.
- Record source and license/provenance for every generated asset.

## Face and speech
Define the speech method. Conventional faces need jaw/mouth controls and a viseme mapping compatible with the chosen lip-sync engine. Include neutral, happy, sad, angry, surprised, fear, and character-specific expressions. Stylised/non-humanoid faces map these concepts to their own anatomy. Accept supplied audio and timed phoneme/viseme cues; do not require a particular TTS vendor.

## Validation states
- `not_run`: no validation performed.
- `failed`: one or more required checks failed.
- `needs_review`: automated checks passed but visual/performance review remains.
- `passed`: all configured automated checks passed and required review is recorded.

Never mark a character passed without evidence for required body, face, speech, animation, and export checks.
