---
name: hdr-and-display
description: "Get a game's picture onto the player's screen correctly. Use when adding or fixing HDR in a game, when it looks washed out, dim, too bright, or the same as SDR, when setting paper white or peak brightness, when judging brightness or color from a screenshot or capture, when a game stretches, crops, or loses UI on 21:9 or 32:9, or when its frame pacing is uneven. Not for HDR photos or video, or for screens in web apps."
---

# HDR and display

The picture passes through the scene, the tone mapper, the output encoding, the operating system, and the panel. A fault in any stage looks like a fault in the art, so find the stage first.

## HDR

HDR adds room above paper white, the brightness of a white page: most pixels should sit where they would in SDR. A scene whose average got brighter lost the effect.

A setting that reads "on" proves only the setting. Check three things, since each can be right while the next is wrong: what the swap chain was created as, what the viewport says it uses, and the pixel values of a captured frame. Windows HDR must also be on for the screen that the game window is on.

In Unreal 5.9, output devices 3 and 4 are ST 2084 (PQ) for 1000 and 2000 nits; 5 and 6 are scRGB, where 1.0 is 80 nits. An offscreen run or one without a window has no HDR output, so it can't test HDR.

Start calibration from what Windows reports for the screen, which is sometimes wrong, and let the player set paper white, peak, and then black level on the game's own scene. Save them per screen.

Draw UI at paper white. A see-through panel looks different blended over PQ, linear, and sRGB values, so check dark translucent panels over a bright scene. In Unreal, `r.HDR.UI.CompositeMode=1` comes closer to the SDR look but not equal.

## What a capture can't show

A PNG from an HDR game went through a conversion that can itself wash it out. Judge highlights from an EXR's numbers. How bright the panel gets, pacing, tearing, and flicker show only on the real screen.

## Wide screens

Check these at the real width: a cropped 16:9 frame shows neither how flat projection stretches the sides nor what goes wrong at the edge of the screen. Hold the vertical field of view and widen the horizontal one. Anchor UI to a central safe area, or let the player choose how wide it spreads. A fixed-camera scene needs a decision: bars, or more scene at the sides that nobody dressed.

## Pacing

Look at the times between presented frames (PresentMon), and then at the screen. Generated frames smooth motion and don't answer input, so judge feel at the rendered rate.
