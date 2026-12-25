---
name: hdr-and-display
description: "Get a game's picture onto the player's screen correctly: HDR output and calibration, UI in HDR, ultrawide and other aspect ratios, variable refresh, frame pacing, and what a screenshot can't show. Use when adding or fixing HDR in a game, when HDR looks washed out, dim, too bright, or the same as SDR, when setting paper white or peak brightness, when judging brightness or color from a capture, when a game stretches, crops, or loses UI on 21:9 or 32:9, or for tearing, stutter, V-Sync, G-SYNC, FreeSync, or Reflex settings. Details are for Unreal 5.9 on Windows; the principles fit any engine. Not for HDR photos or video, or for screens in web apps."
---

# HDR and display

The picture passes through the scene, the tone mapper, the output encoding, the operating system, and the panel. A fault in any stage looks like a fault in the art. Find the stage first.

## What HDR is

- SDR says how bright a pixel is relative to white. HDR10 says it in nits, encoded as PQ (SMPTE ST 2084) in Rec. 2020 colour. scRGB says it in linear steps where 1.0 is 80 nits; values above 1 are brighter than white, and negative ones are colours outside sRGB, both valid.
- **Paper white** is the brightness of a white page: UI and a lit matte wall, often 100 to 300 nits by taste and room. **Peak** is the most the screen can do, for sun glints and sparks.
- HDR adds room above white. A scene whose average got brighter lost the effect. Most pixels should sit where they would in SDR, with only light sources and highlights far above.
- A screen that is given more than its peak clips or remaps it. Map to the real peak yourself, and turn off any second tone mapping (HGiG mode on many TVs).

## Turn it on, and prove it

HDR needs all of these: a screen in HDR mode, Windows HDR on for that screen, a game window on that screen, a swap chain in an HDR format and colour space, and a frame that holds values above paper white.

In Unreal 5.9:

- `r.AllowHDR` allows it for the project, and `r.HDR.EnableHDROutput 1` or `GameUserSettings` turns it on.
- The output device chooses the encoding. Values 3 and 4 are both ST 2084, for 1000 and 2000 nits; 5 and 6 are scRGB.
- An offscreen run has no HDR output, since there is no screen. A run without a window can't test HDR.

Look at evidence of three kinds, because each can be right while the next is wrong: what the swap chain was created as, what the viewport says it is using, and the pixel values of a captured frame. A setting that reads "on" proves only the setting.

| Seen | Likely stage |
|---|---|
| Grey and washed out | HDR values shown as SDR, or SDR content in an HDR mode without conversion |
| Same as SDR | The scene never goes above paper white, or an SDR swap chain that Windows converts |
| Very dark or crushed | sRGB values taken as PQ, or a black level set for another room |
| Neon colours | Rec. 709 values taken as Rec. 2020 without conversion |
| UI glows | UI drawn at peak instead of at paper white |

## Calibrate

Let the player set paper white and peak while looking at the game's own scene, and black level last. Start from what Windows reports for the screen (its HDR calibration app sets it): reported values are sometimes wrong, so keep the sliders. Save them per screen.

## UI in HDR

UI is authored for SDR. Place its white at paper white, and check see-through panels: blending happens in encoded values, so the same 50% panel looks different over PQ, over linear, and over sRGB. In Unreal 5.9 `r.HDR.UI.CompositeMode=1` draws the UI apart and composes it with a 2.4 gamma, which comes closer to its SDR look but not equal. Look at dark translucent panels and soft shadows over a bright scene.

## A screenshot is not the picture

| A capture shows | It can't show |
|---|---|
| Composition, detail, whether something is there | How bright the panel gets, or its local dimming |
| In an HDR format (EXR, HDR PNG, JPEG XR): the values sent out | What the screen made of them |
| One frame | Pacing, tearing, flicker, motion blur of the panel |

A PNG from an HDR game went through some conversion, and a washed-out one may be a fault of that conversion alone. Judge highlights from an EXR's numbers, and the look on the real screen. A photo of the screen shows only gross faults.

## Wide and odd shapes

- Hold the vertical field of view and widen the horizontal one. Holding the horizontal zooms a 21:9 player in.
- Beyond about 100 degrees across, flat projection stretches the edges: a round object at the side of a 32:9 screen turns oval. Lower the field of view or move the camera back.
- Anchor UI to a central safe area, or let the player choose how wide it spreads. A gauge at the far edge of a 32:9 screen is out of sight.
- More pixels cost more: 5120 × 2160 is a third more than 4K. Effects done at the edge of the screen (reflections, motion vectors, culling) meet cases that 16:9 never shows.
- Films and fixed-camera scenes need a decision: bars, or more scene at the sides that nobody dressed.

Render at the real width to check these. A cropped 16:9 frame shows neither the lens nor the culling.

## Pacing

Even frames feel better than fast uneven ones. Variable refresh (G-SYNC, FreeSync) shows each frame when it is ready, within the screen's range.

- To stay inside the range, cap slightly below the refresh rate. With G-SYNC, V-Sync on in the driver only catches frames above the cap. Reflex sets such a cap itself.
- Without variable refresh, a frame that just misses waits for the next one, so 59 frames a second on a 60 Hz screen stutters.
- Generated frames smooth motion and don't answer input. Judge feel at the rendered rate.
- Average frame rate and captures hide pacing. Look at the times between presented frames (PresentMon), and then at the screen.
