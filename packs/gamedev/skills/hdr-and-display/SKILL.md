---
name: hdr-and-display
description: "Get a game's picture onto the player's screen correctly. Use when adding or fixing HDR in a game, when it looks washed out, dim, too bright, or the same as SDR, when setting paper white or peak brightness, when judging brightness or color from a screenshot or capture, when a game stretches, crops, or loses UI on 21:9 or 32:9, or for tearing, uneven frame pacing, V-Sync, G-SYNC, FreeSync, or Reflex settings. Not for HDR photos or video, or for screens in web apps."
---

# HDR and display

The picture passes through the scene, the tone mapper, the output encoding, the operating system, and the panel. A fault in any stage looks like a fault in the art, so find the stage first.

## HDR

**Paper white** is the brightness of a white page, for UI and a lit matte wall, often 100 to 300 nits by taste and room. **Peak** is the most the screen can do, for glints and sparks. HDR adds room above white: most pixels should sit where they would in SDR. A scene whose average got brighter lost the effect.

On a screen it needs all of these: a screen in HDR mode, Windows HDR on for that screen, the game window on it, a swap chain in an HDR format and colour space, and a frame that holds values above paper white. A setting that reads "on" proves only the setting. Check three things, since each can be right while the next is wrong: what the swap chain was created as, what the viewport says it uses, and the pixel values of a captured frame.

In Unreal 5.9:

- `r.AllowHDR` allows it for the project; `r.HDR.EnableHDROutput 1` or `GameUserSettings` turns it on.
- Output devices 3 and 4 are ST 2084 (PQ) for 1000 and 2000 nits; 5 and 6 are scRGB, where 1.0 is 80 nits and negative values are valid colours outside sRGB.
- A run without a window (`-RenderOffscreen`) can draw HDR too, while Windows has HDR on for the display that its window overlaps most, and an EXR it saves holds the values. Only the swap chain needs a window.
- An editor, also one started with `-game`, tone-maps for scRGB with Rec. 709 as its gamut: output device 5 or 6, and 0 in `r.HDR.Display.ColorGamut`. A packaged game on Windows tone-maps for PQ with Rec. 2020: 3 or 4, and 2. So judge wide colour in a package.
- The peak is what Windows reports for the display, which can differ between two starts. For captures that must compare, `SetHDRCalibrationUsed(true)` on `GameUserSettings` makes the nits given to `EnableHDRDisplayOutput` the peak.
- In a running editor, `unreal.GameUserSettings.get_game_user_settings().enable_hdr_display_output(True, 1000)` turns it on for the level view and the game, and `False` in its place turns it off. The console command `shot filename=<path without ending> -nosuffix`, run in the play world, then saves `.exr` for an HDR frame and `.png` for an SDR one. The capture tools of Unreal's MCP server return 8 bits, cut off at 80 nits.

| Seen | Likely stage |
|---|---|
| Grey and washed out | HDR values shown as SDR, or SDR content in an HDR mode without conversion |
| Same as SDR | The scene never goes above paper white, or an SDR swap chain that Windows converts |
| Very dark or crushed | sRGB values taken as PQ, or a black level set for another room |
| Neon colours | Rec. 709 values taken as Rec. 2020 without conversion |
| Highlights clipped or changed | More than the screen's peak sent to it, or a second tone mapping in the screen (HGiG mode turns it off on many TVs) |
| UI glows | UI drawn at peak instead of at paper white |

**Calibration**: start from what Windows reports for the screen, which is sometimes wrong, and let the player set paper white, peak, and then black level on the game's own scene. Save them per screen.

**UI**: a see-through panel looks different blended over PQ, linear, and sRGB values. `r.HDR.UI.CompositeMode=1` draws the UI apart and composes it with a 2.4 gamma, which comes closer to its SDR look but not equal. Check dark translucent panels and soft shadows over a bright scene.

## What a capture can show

| A capture shows | It can't show |
|---|---|
| Composition, detail, whether something is there | How bright the panel gets, or its local dimming |
| In an HDR format (EXR, HDR PNG, JPEG XR): the values sent out | What the screen made of them |
| One frame | Pacing, tearing, flicker, motion blur of the panel |

A PNG from an HDR game went through a conversion that can itself wash it out. Judge highlights from an EXR's numbers, and the look on the real screen.

## Wide screens

Check these at the real width. A cropped 16:9 frame shows neither the lens nor the culling.

- Hold the vertical field of view and widen the horizontal one. Holding the horizontal zooms a 21:9 player in.
- Beyond about 100 degrees across, flat projection turns a round object at the side oval. Lower the field of view or move the camera back.
- Anchor UI to a central safe area, or let the player choose how wide it spreads.
- Effects done at the edge of the screen (reflections, motion vectors, culling) meet cases that 16:9 never shows.
- Fixed-camera scenes need a decision: bars, or more scene at the sides that nobody dressed.

## Pacing

Average frame rate and captures hide pacing. Look at the times between presented frames (PresentMon), and then at the screen.

- With variable refresh (G-SYNC, FreeSync), cap slightly below the refresh rate to stay in range. Reflex sets such a cap itself. With G-SYNC, V-Sync on in the driver only catches frames above the cap.
- Without it, a frame that just misses waits for the next refresh, so 59 frames a second on a 60 Hz screen stutters.
- Generated frames smooth motion and don't answer input. Judge feel at the rendered rate.
