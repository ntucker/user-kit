---
name: game-audio
description: "Make a game's sound, from source to mix: recording, generating, or synthesizing sources, layers that follow the simulation, loops, positioning and spatial cues, music, loudness, and proof of rights. Use when adding or improving sound effects, engines, ambience, impacts, voices, or music in a game, when sounds feel thin, repetitive, synthetic, or muddy, when a loop clicks, when players can't tell where a threat is, when generating audio with ElevenLabs or another service for a game, or when setting loudness and mixing. Names Unreal's tools; the craft fits any engine. Not for podcasts, video voice-over, or web app sounds."
---

# Game audio

A sound tells the player something: what happened, how hard, to what, where, and whether it matters. Decide that first. Realism, layers, and space serve it.

## Source first

Processing can't rescue a dull source. For each important action, make about four alternatives, dry and short, put each into the same few seconds of the game at matched loudness, hide the names, and choose by ear. The louder of two always sounds better, so match before judging.

- **Recordings** of ordinary mechanisms (motors, latches, sheet metal, gravel) carry detail that synthesis lacks. Record parts separately and close, without the room.
- **Generated effects** are quick to vary. ElevenLabs is the recommended service. Describe material, action, perspective, onset, and tail, and ask for one event: "One heavy ceramic relay closing against a metal stop. Two tight contacts 35 milliseconds apart. Close and dry, short decay, no ambience or music." Generate parts, not finished scenes: a baked room, music bed, or fly-by fights the game's own.
- **Synthesis** suits what must answer the simulation at once: tones, pressure, wind, resonance.
- **Libraries** are fast and recognizable.

Generation is paid. Estimate a batch before starting it, and ask about the status of a running job instead of submitting it again. Make the files ahead of time and ship them: a game must not need the service to play.

Keep a record beside every source: who or what made it, the address or job id, the model and prompt, the licence or plan at that date, a hash, and the edits. Some libraries forbid use with AI tools, and some services forbid standalone redistribution of the files. Read the terms for the use you have.

## Layers that follow the game

- **Continuous sounds** (engines, wind, crowds): several loops for real states, such as idle, load, and coasting, crossfaded by what the simulation knows. One loop bent in pitch sounds like one loop. Lifting off and accelerating at the same speed must differ.
- **Events**: an attack that says what was hit, a body that says how big, and a tail that says where. Choose each layer by material and strength, so contact force changes the character and not only the volume.
- **Repetition** gives a game away. Several takes, no immediate repeat, and small changes of pitch and level. Large random pitch makes objects change size.
- **One cause, one sound.** A scrape that restarts every frame, or an impact played by both objects, doubles. Start, update, and end a continuous contact as one voice.
- **Limit voices by meaning.** When too many play, drop the quiet and the far, never the warning.

## Loops

A loop must join in phase, level, and character. Cut at matching zero crossings or crossfade the end into the start, and listen to ten rounds: a feature that stands out once becomes a rhythm. Lossy formats can add silence at the ends, so check the imported asset, not only the file. Music that loops needs its tail to ring over the start.

## Where it is

- Position a few mono sources that matter. Music stays stereo, and so do sounds from the player's own machine.
- Left and right come cheaply. Front, back, and height need binaural rendering on headphones, and the filters suit some ears better than others.
- Exactly one stage makes sound binaural or virtual surround. When the game, the operating system, and the headset each do it, direction turns to mush.
- Apply distance loss and Doppler once, from the real positions. Fake emitter positions break any system that computes reflections from them.
- Early reflections tell the size and nearness of walls. A long reverb tail adds scale and takes away direction: in one measured render it halved the level difference between the ears for a passing vehicle.

## Mix

- Leave room by frequency. An engine, an explosion, and a bass line all want the band below 250 Hz. Look at each group alone before turning anything down.
- Duck briefly for what matters: 2 to 4 dB for 100 to 250 ms under a warning or a hit makes room without pumping.
- Measure loudness over a real stretch of play, not over one effect. Choose a target by platform and genre and hold every scene to it, with true peak below about −1 dBTP. For example, console guidance is often near −24 LUFS integrated and many PC games are louder.
- Offer separate volumes for music, effects, and voice. Give a cue that matters a second channel, visual or haptic, for players who can't hear it.

## What a check can show

| Check | Shows | Doesn't show |
|---|---|---|
| Meters on a recorded mix | Loudness, clipping, dropouts, masking | Whether it is good |
| A recording of one group | That a sound fired, once, at the right moment | How it sits in the mix |
| An offline render of a scene | The source and the arrangement | Delay, device output, what the engine really does |
| Blind trials with the picture hidden | Whether players hear side, height, and distance | Fatigue after an hour |
| A person on the real headphones or speakers | All of it, for one listener and one device | Other devices; try a plain stereo fallback |

An agent that can't listen can meter, view a spectrogram, and compare event logs. It says so, and leaves taste to a person. An engine started without sound, as for tests, proves nothing about audio.

In Unreal, MetaSounds build layers from game parameters, submixes and Audio Modulation do the ducking, and Audio Insights shows which voices play.
