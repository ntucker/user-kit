# How UE 5.9's real-time path tracing kernel works

**This describes the real-time kernel, not the offline reference kernel** that most Unreal documentation means by "the path tracer".

Tags: **[S]** read from the UE 5.9.0 source, not measured. **[M]** also seen in one game, RTX 5090 class. **[P]** general principle, not traced in source.

Contents: [Two kernels](#two-kernels) · [One path, step by step](#one-path-step-by-step) · [What this kernel does not do](#what-this-kernel-does-not-do) · [Outside the kernel](#outside-the-kernel) · [Light and emissive units](#light-and-emissive-units)

UE 5.9.0, D3D12. Shader paths are under `Engine/Shaders/Private/PathTracing/`, C++ under `Engine/Source/Runtime/`. Each citation gives the symbol to search for, then its line in UE 5.9.0. Lines move between engine versions. The symbol is the durable part.

## Two kernels

Real-time games run the second.

| Kernel | Shader | Used when |
|---|---|---|
| Reference | `PathTracing.usf` with `PathTracingCore.ush` | The progressive viewport and offline renders |
| Real-time | `PathTracingDebug.usf`, the `PATH_TRACER_PRIMARY_RAYS` branch | `r.PathTracing.Visualize=PrimaryRays` |

Everything below describes the real-time kernel unless it says otherwise.

**A project may patch the kernel.** Read its patches before trusting a line number here.

## One path, step by step

| # | Step | What happens | Where [S] |
|---|---|---|---|
| 1 | **Paths per pixel** | `r.PathTracing.Visualize.SamplesPerPixel` paths per traced pixel, each up to `r.PathTracing.MaxBounces` bounces. Early bounces run as separate dispatches (`r.PathTracing.CompactionDepth`). | `CVarPathTracingVisualizeSamplesPerPixel` and `CVarPathTracingMaxBounces` in `Renderer/Private/PathTracing.cpp` (4107-4109); the bounce loop in `PathTracingDebug.usf` (1411) |
| 2 | **Find the opaque surface** | One ray that skips translucent surfaces finds the nearest opaque hit, and that surface's hit shader runs the material once. With Shader Execution Reordering, hits after the camera ray are regrouped by shader before shading. Textures are sampled with no mip selection. | `TraceTransparentRay` in `PathTracingDebug.usf` (160-201); `NvReorderThread` (196); `USE_RAYTRACED_TEXTURE_RAYCONE_LOD` set to 0 in `PathTracing.cpp` (2934) |
| 3 | **Translucent layers** | The stretch in front of that hit is traced again: once per translucent surface in the way, plus a last trace that finds nothing. Each layer runs its material. Only one hit among the layers and the opaque surface, chosen at random, is lit and continued. Skipped entirely when `r.PathTracing.Visualize.IncludeTranslucent=0`. | the loop under `PATH_TRACER_INCLUDE_TRANSLUCENT` in `TraceTransparentRay` (240-328) |
| 4 | **Any-hit shader** | Opaque materials compile none. A **masked** material that is not dithered runs its material to read the mask for every candidate triangle a ray crosses, on every kind of ray. How much of the material the compiler keeps there was not checked. **Translucent**, modulate, alpha-composite and dither-masked materials return at once on camera and bounce rays, where they are step 3 layers, and run on shadow rays. **Additive** materials have none and never meet shadow rays. | `NeedsAnyHitShader` in `Renderer/Private/PathTracing.cpp` (2852-2866); `PathTracingMaterialAHS` in `PathTracingMaterialHitShader.usf` (1383-1434) |
| 5 | **Emission** | The hit's emissive value is added: always on camera rays, on bounce rays only when emissive lighting is enabled. This is the only way emissive geometry lights anything. No step samples it as a light. | `EnableEmissive` and `UnpackRadiance` in `TraceTransparentRay` (349-351) |
| 6 | **Which lights** | Before the frame, finite lights are sorted by their bounds (attenuation radius, spot cone, rect barn doors) into three grids of columns, one per world axis. A column keeps at most `r.PathTracing.LightGridMaxCount` lights (default 128, limit 256 less the directional and sky lights) and drops the rest. Each hit uses whichever of its three columns holds the fewest. A column's width is the box around all finite lights divided by `r.PathTracing.LightGridResolution` (default 256). Directional and sky lights are added to every hit. Lighting channels are not read. | `MaxVisible` in `PathTracingBuildLightGrid.usf` (56-112); `CVarPathTracingLightGridMaxCount` in `PathTracing.cpp` (575); `LightGridLookup` in `Light/PathTracingLightGrid.ush`, called from `PathTracingDebugCore` (473) |
| 7 | **Direct light** | For **every** light in the column: sample a point on it, evaluate the surface's reflectance toward it, and test whether the bounce direction meets it. This is arithmetic, with no rays. A light that casts no shadow and has no light function is added here in full. Of the rest, one candidate is kept at random, weighted by its brightness before any shadow test. A light is found this way only at hits inside its bounds. | the light loop under `LIGHT_LOOP_METHOD == 2` in `PathTracingDebugCore` (678-795): `SampleLight`, `EvalMaterial`, `TraceLight`; the no-shadow case tests `bCastShadows` (706); `LightContribToSelectionWeight` (441) |
| 8 | **One shadow ray** | A single shadow ray is traced for the kept candidate. It stops at the first occluder and runs no closest-hit shader, so opaque occluders cost traversal only. Masked and translucent occluders run step 4. | `TraceShadowRay` (87-103), called once after the loop (902) |
| 9 | **Next bounce** | A direction is sampled from the material. The path remembers the roughest surface it has met, and later hits are shaded at least that rough. So a smooth surface reached after a rougher bounce is blurred, which softens caustics to cut noise. Two smooth mirrors facing each other stay sharp. It is always on in this kernel: `r.PathTracing.ApproximateCaustics` is read only by the reference kernel. | `SetPathRoughness` in `PathTracingDebugCore` (824) |
| 10 | **Stop** | The path ends at the bounce limit, on a miss, or earlier at random (Russian roulette): it continues with probability equal to the square root of the fraction of energy the surface kept. Each contribution found after the camera hit is clamped at the post-process "max path intensity" (24 by default), relative to exposure. Light at the camera hit is not clamped. | `bLastBounce` (806) and `ContinuationProb` (856-861) in `PathTracingDebugCore`; `MaxPathIntensity` in `PathTracingPathState.ush` (284-300); default in `Engine/Private/Scene.cpp` (681) |

## What this kernel does not do

The stock kernel, unpatched: [S]

- **No fog, clouds or other Unreal volumes.** It only darkens light inside solid glass-like surfaces (`GetSigmaT` in `TraceTransparentRay`, 346-347). A project that shows gas, smoke or dust has added its own path. Use that, and check one exists before planning a volume.
- **No subsurface scattering.** It is folded into diffuse colour (`GetMaterialSSSInfo` in `PathTracingDebugCore`, 478-483).
- **No decals beyond the camera ray.** They are applied on the camera hit only, so they vanish in reflections (`IsDecalReceiver` under `PATH_TRACER_KERNEL_CAMERA`, 211-230).
- **No lighting channels.** The light loop never reads them (`PrimitiveLightingChannelMask` is used only under `LIGHT_LOOP_METHOD == 0`).
- **No ReSTIR, light tree, path guiding or adaptive sampling.**
- **No reconstruction guides past the camera hit.** Reflections in motion get less help than surfaces.

## Outside the kernel

- **Rays hit the ray tracing mesh.** For a Nanite mesh that is its fallback, unless `r.RayTracing.Nanite.Mode` is 1 (the streamed full mesh) or 2 (clusters), or the mesh has a Ray Tracing Proxy (`GNaniteRayTracingMode` in `Engine/Private/Rendering/NaniteResources.cpp`, 198; `FMeshRayTracingProxySettings` in `Engine/Classes/Engine/EngineTypes.h`). Detail that is not in that mesh is not in the picture. [S]
- **Rigid motion** changes an instance's transform in the top-level structure. [P]
- **Deforming geometry** rebuilds or refits its own structure every frame. World Position Offset is ignored by rays unless the component opts in with `bEvaluateWorldPositionOffsetInRayTracing`, and opting in makes the mesh dynamic (`Engine/Private/Components/StaticMeshComponent.cpp`, 233; `bDynamicRayTracingGeometry` in `Engine/Private/StaticMeshSceneProxy.cpp`, 359-377). Skinned meshes were not checked. [S] [P]
- **Procedural mesh sections** build their ray tracing geometry when a section is created or updated, not every frame (`RayTracingGeometry.InitResource` in `Engine/Plugins/Runtime/ProceduralMeshComponent/Source/ProceduralMeshComponent/Private/ProceduralMeshComponent.cpp`, 158-180). [S]
- **Instances** of one static mesh share its bottom-level structure. Each adds a top-level entry. Not traced in source. [P]
- **Off-screen objects** stay in the ray tracing scene. Instance culling is off under the path tracer, whatever `r.RayTracing.Culling` says (`GetCullingMode` in `Renderer/Private/RayTracing/RayTracingInstanceCulling.cpp`, 69-78). Hierarchical instanced meshes, the usual foliage component, are still culled from rays by angle or distance unless `r.RayTracing.Geometry.InstancedStaticMeshes.Culling=0` (`Engine/Private/InstancedStaticMesh.cpp`, 128-158 and 1726-1795). [S]
- **Ray tracing geometry has a memory pool** (`r.RayTracing.ResidentGeometryMemoryPoolSizeInMB`). [S]
- **Each distinct material** is its own hit shader in the ray tracing pipeline. [P]
- **A new hit shader** joins a pipeline that compiles in the background (`r.RayTracing.NonBlockingPipelineCreation` in `Renderer/Private/RayTracing/RayTracingMaterialHitShaders.cpp`). Until that pipeline is adopted the object draws with a flat black default (`PathTracingDefaultHitShader.usf`). [S] [M]
- **To see how many lights reach each place**, `r.PathTracing.Visualize LightGridCount` exists. Not tried. [S]

## Light and emissive units

For making a glowing face and its light agree. Read from source; one packaged test confirmed the rect light factor. [S]

- **Rect lights emit twice the entered intensity.** In candelas, radiance is 2·I·C/(W·H) cd/m². Enter half the real intensity (`RectLightComponent.cpp`, `RectLightSceneProxy.cpp`).
- **Point lights carry no factor.** Radiance is I·C/(π·R²) for source radius R (`PathTracingPointLight.ush`).
- **Light colour is not normalised**, so a coloured light emits less than its candela figure photometrically.
- **An emissive value is luminance** in cd/m², with no π, at the same pre-exposure as lights (`PathTracingMaterialHitShader.usf`).
- **`bAffectDynamicIndirectLighting=false`** on a primitive hides it from indirect and reflection rays while the camera, including through refraction, still sees it (`RayTracingInstanceMask.cpp`).
- Procedural mesh UVs are stored as half floats and overflow above 65,504, which matters if a UV carries a luminance.
