# What costs what under real-time path tracing

Most rendering advice, and most of what a language model has learned, assumes rasterization. Under path tracing several of those habits are wrong in both directions: they avoid things that are cheap and reach for things that are dear.

**This file prices things. It permits nothing.** A project's lighting rules, quality settings, and approval steps come first. Nothing here is a reason to add a stand-in light, lower a quality setting, or remove detail the art needs. The "So" and "Do" columns are options to try and bench. Any that changes the picture is a look change, which a project may need to approve.

**Scope.** Unreal's path tracer run in real time with DLSS Ray Reconstruction, UE 5.9.0. The "Step" columns are step numbers in the companion file on UE 5.9's real-time kernel (`mechanism-ue5.9.md`, linked from the skill), which is the source of truth. That file and this one describe the **real-time kernel, not the offline reference kernel**.

Contents: [Two budgets](#two-budgets) · [Cheap here](#cheap-here) · [Expensive here](#expensive-here) · [Lights](#lights) · [Glowing things](#glowing-things) · [What the cost grows with](#what-the-cost-grows-with) · [Laying out a scene](#laying-out-a-scene)

How each claim is known:

- **[S]** read from the UE 5.9.0 source, not measured.
- **[M]** measured in one game, UE 5.9, RTX 5090 class, with its own changes to the engine's path-tracing kernel. A guide to size and direction, not a number to plan with.
- **[P]** general principle, not checked in the engine.

None of it was measured in your scene. Use it to choose what to try and what to bench.

Terms a raster reader may not know:

- **Acceleration structure**: the tree rays search to find triangles. Each mesh has a bottom-level one. The scene has one top-level structure that lists every placed instance.
- **Refit**: update a mesh's structure after its vertices moved.
- **Hit shader**: a material's shader for rays. **Any-hit shader**: the part that runs for a candidate triangle before the ray knows it is the nearest.
- **Fireflies**: isolated very bright pixels from a rare bright path.
- **Reconstruction**: the denoiser and upscaler that turn one noisy sample per pixel into the picture.
- **Caustics**: light focused by a mirror or glass onto another surface.
- **Barn doors**: the flaps that narrow a rect light's beam.

## Two budgets

**Time.** Roughly traced pixels × samples × bounces × (rays + shading at each hit + lights reaching each hit), plus acceleration structure updates, reconstruction, and a raster depth and motion pass that may still run. "Traced pixels" is the resolution DLSS renders at, not the output.

**Stability.** At about one sample per pixel, light that is hard to find does not slow the frame. It arrives as noise, and reconstruction turns the noise into shimmer, smear or lag. A scene can hold its frame rate and still fail on this budget, so check it in motion.

## Cheap here

Raster habit says to hold back on these. Here they cost little.

| Raster habit | Here | So | Step |
|---|---|---|---|
| Keep triangle counts down | A ray's cost grows slowly with the triangles in a mesh. Added surfaces still cost time and memory. [P] [M] | Model real detail in static meshes, within the memory budget. Rays hit the ray tracing mesh, so the detail must be in it. A raster depth pass may still draw those triangles. | 2, Outside |
| Avoid many copies of an object | Copies share one bottom-level structure. Each adds a top-level entry. [P] | Repeat modules. Unique meshes are what fill memory. | Outside |
| Moving objects are a cost | A rigid move is a transform update. [P] | Animate rigid parts, doors, vehicles and machinery. | Outside |
| Cull what the camera cannot see | Off-screen objects stay in the ray tracing scene and show in reflections and shadows for no extra pass. [S] | Compose with off-camera things: a light, ship or structure seen only in a reflection. | Outside |
| Layered opaque geometry is overdraw | A ray stops at the nearest opaque hit and shades it once. [S] | Dense, overlapping opaque structure is fine. | 2 |
| Each shadow-casting light is a pass | No shadow maps. One shadow ray per hit, whatever the number of lights. [S] | Shadows are not what a light costs. See [Lights](#lights). | 8 |
| Soft shadows cost extra | A soft shadow uses the same one ray as a hard one. Its noise sits in the penumbra, which widens with the emitter. [S] [P] | Size a light for the look, not for cost. | 7, 8 |
| Reflections, bounce light, contact shadows and occlusion are separate effects | They come from the same paths. [P] | Use polished metal, coloured bounce and fine contact detail. | 2, 9 |
| A moving light invalidates cached shadows | Nothing is cached per light. [P] | Move lights. Fast-moving shadows can still lag in reconstruction. | 6 to 8 |

## Expensive here

Raster habit treats most of these as cheap.

| What | Why | Do | Step |
|---|---|---|---|
| **Traced resolution** | Cost follows it, though less than in proportion. In one game a picture with a sixteenth of the output pixels took about a third of the GPU time. [M] | Usually the player's or the project's setting. Use it to size a problem, not to fix a scene. | 1 |
| **Cutouts**: masked materials on grilles, fences and foliage cards | The material runs to read the mask for every masked triangle a ray crosses, on camera, bounce and shadow rays alike. Cost grows with the masked layers along a ray. Dither-masked materials behave as translucent instead. [S] In one model a mask on a few of the triangles ran the same as a mask on all of them; neither was compared with opaque. [M] | Where rays cross many masked layers, bench opaque geometry against the mask. A mostly empty fence may differ. Thin geometry has its own stability cost, so judge both in motion. | 4 |
| **Stacked translucency**: sprite smoke, many panes, particles | Each layer in front of the opaque hit is another trace and another material run. Only one of the layers and the surface behind them is lit per path, so stacks add noise too. Each layer a shadow ray crosses runs its material again, additive ones excepted. [S] | Keep the layers the art needs and avoid stacking more along one line of sight. | 3, 4 |
| **Deforming geometry** | Rebuilt or refitted every frame. [S] [P] | Build from rigid pieces. Update procedural meshes only when they change. | Outside |
| **Small bright emissive surfaces** | Their light is found only when a bounce happens to hit them, and what a bounce finds is clamped. So a small bright one gives fireflies and too little light. [S] | Pair it with a light actor. See [Glowing things](#glowing-things). | 5, 10 |
| **A bright light that is blocked** | Each hit traces one shadow ray, to a light picked at random, and a light that would be brighter if nothing were in the way is picked more often. Occlusion and light functions are not considered. A sun outside a roof, or a projector whose pattern is black here, takes most rays from the lamps that light the place. [S] [M] | Keep a finite light's bounds off places it cannot reach. A directional or sky light has no bounds, and the stock kernel cannot exclude it from one place: lighting channels are ignored. Let it reach the place, accept the noise, or change light selection as a project decision. | 6, 7, 8 |
| **Light that arrives late**: through a small opening, or after several bounces | Few paths find it, so it is noise. [P] | Move or enlarge the real source or the opening so the light arrives directly. | 9, 10 |
| **Long paths**: mirror chains, white rooms | A path ends early only when it has lost energy. Mirrors and bright surfaces lose little, so every pixel pays every bounce and the light loop each time. Nested mirror images stay sharp and stop at the bounce limit. Roughening a mirror does not shorten paths. Only absorbing light, or an opening the path can leave by, does. [S] | This is a look decision. Size it by profiling before changing a place. | 9, 10 |
| **Sharp caustics** | Blurred by design to cut noise, so they come out soft. [S] | A sharp one needs a separate simulation, which is an approximation a project may need to approve. | 9 |
| **Material cost** | The material runs once per opaque hit and once per translucent layer, at every bounce, on hits scattered across the scene. [S] Reordering regroups them. [M] | The Path Tracing Ray Type Switch node can swap in a cheaper graph by ray type. Both graphs compile into the shader, so it may save nothing. The type is the path's first scatter, not the current ray, and its IndirectSpecular input is what mirrors and glass show. It changes the picture, so bench it first. [S] | 2, 3 |
| **Busy textures** | Hits sample textures at full resolution, with no mip selection. Fine patterns far away or in reflections become noise. [S] | Keep high-frequency detail where it is seen large. | 2 |
| **A material first seen during play** | Its hit shader joins a new pipeline that compiles in the background. Until then the object is flat black. [M] | Have its materials in the scene and not hidden, all at once. Far away is fine. A hidden object requests no hit shaders, and a later material restarts the wait. Move a finished object into view. | Outside |
| **Thin, fast or flickering detail** | Reconstruction has too few samples to follow it. [P] | Judge in motion, at speed. Prefer members the traced resolution can resolve. | Stability |

### Lights

Light count is neither free nor priced as in raster. [S]

- **Time** grows with the lights whose bounds cover one place. Step 7 evaluates the surface against each of them at every hit of every bounce. It is arithmetic, not rays.
- **Noise** grows with the same number, because step 8 has one shadow ray to share among them.
- **A light costs nothing where its bounds do not reach**, down to one grid cell. Tight attenuation radii, cones and barn doors are the control. Lamps closer together than a cell share a loop, and one far light with a huge radius coarsens the grid for all. Directional and sky lights have no bounds and are in every hit's loop.
- **A light shows in a reflection only on surfaces inside its bounds.** Inferred from steps 6 and 7, not seen in a frame.
- **Past the per-column limit, lights vanish** with no warning.
- **A light that casts no shadow and has no light function adds no noise and needs no ray.** It also shines through walls, and a project's lighting rules may forbid it.

So place many lights along a route, each with tight bounds, and few that overlap at any one spot.

### Glowing things

A lamp needs two parts: geometry to be seen, and a light actor to illuminate. By default lights are invisible to camera rays (`r.PathTracing.VisibleLights`). [S]

To make the pair count once: [S]

1. Put the light just in front of its glowing face, or inside its dome.
2. Stop the glowing geometry casting shadows, or the lamp is shadowed by its own lens.
3. Exclude the glowing face from bounce and reflection rays (`bAffectDynamicIndirectLighting=false`), so it is seen directly but lights nothing twice. The flag is per component, so the face must be its own. Mirrors then show the light's shape, not the face. Give the light the face's size, and keep its bounds over every surface that should reflect it.
4. Match the units. A rect light emits twice its entered intensity, and an emissive value is luminance. Read from source, provisional.

Emissive alone is enough for a surface that is large, or that need not light anything.

## What the cost grows with

The slow part's share of the frame is the most you can win. These are the things to vary when you look for what a cost depends on.

1. Traced resolution and bounce count. Both are usually the player's or the project's settings, and bounces set the look. Use them to size a problem.
2. Masked and translucent layers along rays.
3. Per-frame acceleration structure rebuilds.
4. Path length: mirrors and bright surfaces.
5. Lights reaching each place, and bright lights that are blocked there.
6. Material cost.
7. Added surfaces and unique meshes, which cost memory first.

**These raster fixes gain nothing for rays:** occlusion and frustum culling, level-of-detail chains for speed, draw-call merging, texture atlases, and limits on light count for its own sake. A raster depth and motion pass may still run under the tracer, and raster's rules still apply to that pass.

**A project may forbid these outright:** fill lights, baked lighting and screen-space lighting. It may also require approval before any cut in quality. Check its lighting rules.

## Laying out a scene

Spend where it is cheap, and arrange the scene so the hard cases do not arise.

- **Spend on** dense static detail, repeated modules, rigid motion, polished and layered opaque surfaces with something worth reflecting, off-camera subjects that appear in reflections, and lamps built as in [Glowing things](#glowing-things).
- **Light places directly.** A room lit by line of sight to its sources is clean. The same room lit only through a doorway or by bounce is noisy.
- **A sun or sky above a roof competes for every shadow ray inside.** The stock kernel cannot exclude it from one place. Let it in through real openings, or raise it as a project decision.
- **Separate the dear things in space.** Put glass stacks, mirrors and clusters of lights where the player looks, with room between them, so one path rarely meets two.
- **Concentrated light and intricate silhouettes are worth having.** They are stability risks, not time costs, so prove them in motion.
