# NEXUS Lab – Renderer-Benchmark und Asset-Test

Status: Test, nichts veröffentlicht.

| Renderer | Bilder | Median s/Bild | Mittel | Max | 1. Bild je Job | Hochrechnung 61 s / 75 s (min, 20 Runner) | MP4 |
|---|---|---|---|---|---|---|---|
| CYCLES | 0 | – | – | – | – | – | Fehler: keine Berichte |
| EEVEE | 0 | – | – | – | – | – | Fehler: keine Berichte |
| WORKBENCH | 300 | 1.74 | 1.74 | 4.61 | 4.03 | 2.7 / 3.3 | ja, 10.0 s |

Hochrechnung = Bilder × Median ÷ 20 Runner + Szenenaufbau; ohne Warteschlange, Download und Zusammenbau.

## human
```json
{
 "asset": "kaykit_adventurers/gltf/Rogue.glb",
 "armature": "Rig",
 "animations_used": [
  {
   "action": "Walking_A_Rig",
   "start": 0,
   "end": 110,
   "clip_frames": 32.0
  },
  {
   "action": "Interact_Rig",
   "start": 110,
   "end": 160,
   "clip_frames": 39.0
  },
  {
   "action": "Cheer_Rig",
   "start": 160,
   "end": 220,
   "clip_frames": 50.0
  },
  {
   "action": "Unarmed_Idle_Rig",
   "start": 220,
   "end": 300,
   "clip_frames": 32.0
  }
 ],
 "animations_available": 76,
 "hidden_props": [
  "1H_Crossbow",
  "2H_Crossbow",
  "Knife",
  "Knife_Offhand",
  "Throwable"
 ]
}
```

## cat
```json
{
 "original_height": 2.543,
 "scale": 0.4129,
 "bbox_original": [
  -0.624,
  -0.546,
  0.01,
  0.624,
  0.572,
  2.553
 ],
 "asset": "cat_pilot/CatPilot.blend",
 "objects": [
  "CatPilot",
  "Armature"
 ],
 "dropped_objects": [
  "Hemi",
  "Camera"
 ],
 "textures_fixed": 1,
 "actions_available": [
  "Cheer (0-60)",
  "Default (0-80)",
  "DefaultAnim (0-0)",
  "FlyingPlane (0-40)",
  "GogglesOn (0-0)",
  "PutOnGoggles (0-76)",
  "PutOnGogglesBlink (0-90)",
  "Run (0-55)",
  "Walk (0-80)",
  "WalkBlink (0-80)"
 ],
 "animations_used": [
  {
   "action": "Walk",
   "start": 0,
   "end": 150,
   "clip_frames": 80.0
  },
  {
   "action": "Cheer",
   "start": 150,
   "end": 300,
   "clip_frames": 60.0
  }
 ]
}
```
