---
name: game-audio
description: "Make a game's sound, from source to mix: recording, generating, or synthesizing sources, layers that follow the simulation, loops, positioning and spatial cues, music, loudness, and proof of rights. Use when adding or improving sound effects, engines, ambience, impacts, voices, or music in a game, when sounds feel thin, repetitive, synthetic, or muddy, when a loop clicks, when players can't tell where a threat is, when generating audio with ElevenLabs or another service for a game, or when setting loudness and mixing. Names Unreal's tools; the craft fits any engine. Not for podcasts, video voice-over, or web app sounds."
---

# Game audio

A sound tells the player what happened, how hard, to what, where, and whether it matters. Decide that first.

## Source first

Processing can't rescue a dull source. For each important action, make about four dry, short alternatives, play each in the same few seconds of the game at matched loudness, and choose by ear without knowing which is which.

- **Recordings** of ordinary mechanisms (motors, latches, sheet metal, gravel) carry detail that synthesis lacks. Record parts separately and close, without the room.
- **Generated effects** are quick to vary. ElevenLabs is the recommended service. Describe material, action, perspective, onset, and tail of one event, for example: "One heavy ceramic relay closing against a metal stop. Two tight contacts 35 milliseconds apart. Close and dry, short decay, no ambience or music." Generate parts, not scenes: a baked room, music bed, or fly-by fights the game's own.
- **Synthesis** suits what must answer the simulation at once: tones, pressure, wind, resonance.

Generation is paid: estimate a batch first, and ask for the status of a running job instead of submitting it again. Make the files ahead of time and ship them, so that the game needs no service to play.

Record each source as skill "game-assets" describes. Some libraries forbid use with AI tools, and some services forbid redistributing the files on their own.

## Follow the game

- **Continuous sounds** (engines, wind, crowds): crossfade several loops of real states, such as idle, load, and coasting, by what the simulation knows. One loop bent in pitch sounds like one loop.
- **Events**: an attack that says what was hit, a body that says how big, a tail that says where. Choose each by material and strength, so that force changes the character and not only the volume.
- **Repetition**: several takes, no immediate repeat, small changes of pitch and level. Large random pitch makes objects change size.
- **One cause, one voice.** A scrape restarted every frame, or an impact played by both objects, doubles. Start, update, and end a contact as one voice.
- **Too many voices**: drop the quiet and the far, never a warning.
- **Loops** must join in phase, level, and character. Listen to ten rounds, on the imported asset: lossy formats can add silence at the ends, and a feature that stands out once becomes a rhythm.

## Where it is

- Position mono sources. Music and the player's own machine stay stereo.
- Exactly one stage makes sound binaural or virtual surround. When the game, the operating system, and the headset each do it, direction turns to mush.
- Apply distance loss and Doppler once, from the real positions. Fake emitter positions break any system that computes reflections from them.
- A long reverb tail adds scale and takes away direction: in one measured render it halved the level difference between the ears for a passing vehicle.

## Mix

- Measure loudness over a real stretch of play, and hold every scene to one target for the platform and genre, with true peak below about −1 dBTP. Console guidance is often near −24 LUFS integrated; many PC games are louder.
- Duck 2 to 4 dB for 100 to 250 ms under a warning or a hit: enough to make room without pumping.
- Give separate volumes for music, effects, and voice, and give a cue that matters a visual or haptic second channel.

In Unreal, MetaSounds build layers from game parameters, submixes and Audio Modulation do the ducking, and Audio Insights shows which voices play.

## What a check can show

| Check | Shows | Doesn't show |
|---|---|---|
| Meters on a recorded mix | Loudness, clipping, dropouts, masking | Whether it is good |
| A recording of one group | That a sound fired, once, at the right moment | How it sits in the mix |
| An offline render of a scene | The source and the arrangement | Delay, device output, what the engine really does |
| Blind trials with the picture hidden | Whether players hear side, height, and distance | Fatigue after an hour |
| A person on the real headphones or speakers | All of it, for one listener and one device | Other devices |

An agent that can't listen can meter, view a spectrogram, and compare event logs. It says so, and leaves taste to a person. An engine started without sound, as for tests, proves nothing about audio.
