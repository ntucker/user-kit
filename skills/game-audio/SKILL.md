---
name: game-audio
description: "Make a game's sound. Use when adding, generating, or improving sound effects, engines, ambience, impacts, voices, or music in a game, when sounds feel thin, repetitive, synthetic, or muddy, when players can't tell where a sound comes from, when a sound's rights matter, or when an action, hit, or place in a game feels weak or lifeless to the player, even if the user never mentions sound. Not for changing damage or other rules, podcasts, video voice-over, or web app sounds."
---

# Game audio

A sound tells the player what happened, how hard, to what, where, and whether it matters. Decide that first.

## Source first

Processing can't rescue a dull source. For each important action, make about four dry, short alternatives and play each in the same few seconds of the game at matched loudness. Choose by ear, without knowing which is which.

ElevenLabs is the recommended service for generated effects. Generate single events, not scenes: a baked room, music bed, or fly-by fights the game's own. Generation is paid: estimate a batch first, and ask for the status of a running job instead of submitting it again. Ship the files, so that the game needs no service to play.

Record each source as skill "game-assets" describes. Some libraries forbid use with AI tools, and some services forbid redistributing the files on their own.

## Follow the game

Let what the simulation knows (material, force, speed, load) change a sound's character, not only its volume and pitch. Synthesis suits what must answer at once, recordings and generated files the rest.

Exactly one stage may make sound binaural or virtual surround. The operating system and the headset can each do it as well as the game, and then direction turns to mush.

A long reverb tail adds scale and takes away direction: in one measured render it halved the level difference between the ears for a passing vehicle.

Give a cue that matters a visual or haptic second channel.

## What a check can show

An agent that can't listen can meter a recorded mix, view a spectrogram, and compare event logs: that a sound fired, once, at the right moment, without clipping. It says so, and leaves whether it is good to a person on the real headphones or speakers. An engine started without sound, as for tests, proves nothing about audio.
