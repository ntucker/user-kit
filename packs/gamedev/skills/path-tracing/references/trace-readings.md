# What a trace of the tracing pass shows

Every result is another team's, on its own game and GPU, so each remedy is an option to bench, and it changes nothing where the rays wait for something else.

| Reading | What the rays may wait for | Remedy in the source |
|---|---|---|
| Few active threads per warp in ray generation or hit shaders | Rays in one warp that need different code | Shader execution reordering: 38% to 70% active, 4.08 to 3.63 ms [1]. Keep its hint to the fewest bits that separate real groups, and test against no hint [3]. |
| Many live state bytes at a trace or reorder call (RT Live State) | State saved and reloaded around each call. Reordering adds to it, and L2 traffic rises. | Narrow scopes, half precision, packing: 222 to 84 bytes took 3.63 to 3.08 ms with reordering on, and nothing with it off [1]. |
| Many samples in any-hit shaders | Traversal that stops to run an alpha test | Opacity micromaps: 17% to 3% of samples, 7.90 to 3.58 ms [2]. Or an opaque flag on rays where alpha does not matter, which about doubled warp occupancy [3]. Reordering did not help here [3]. |
| Low SM warp occupancy | Registers: too many values live at once. The any-hit case lowers it too. | Smaller payloads with access qualifiers. Check that the compiler has not unrolled loops [3]. |
| A program of tens of thousands of instructions | Fetching its own code | One engine had 24K instructions because code was repeated per static resource binding. Bindless access halved them, 20.8 to about 16.9 ms [4]. |
| Many samples in ray tracing traversal | Many separate bottom-level structures to cross | Merging static bottom-level structures, as an extreme case: 14.7 to 11.4 ms [3]. |

1. NVIDIA, [Shader execution reordering and live state reductions in Indiana Jones](https://developer.nvidia.com/blog/path-tracing-optimization-in-indiana-jones-shader-execution-reordering-and-live-state-reductions/). RTX 5080, traced at 1080p.
2. NVIDIA, [Opacity micromaps in Indiana Jones](https://developer.nvidia.com/blog/path-tracing-optimizations-in-indiana-jones-opacity-micromaps-and-compaction-of-dynamic-blass/). Same setup, a jungle scene.
3. NVIDIA, [Real-Time Path Tracing in Games](https://github.com/NVIDIA-RTX/Whitepapers/tree/main/pt_performance_whitepaper), June 2026. Its reordering and any-hit case ran on an RTX 5090 at 1080p; the merging case names no setup. It covers more remedies than this table.
4. A [press report](https://wccftech.com/re-engine-path-tracing-ser-restir-gi-dlss-rr/) of Capcom's GDC 2026 talk. RTX 5090, 4K. The talk's slides do not name the reading.
