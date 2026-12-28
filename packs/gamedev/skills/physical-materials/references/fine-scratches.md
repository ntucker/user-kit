# Fine scratches with slope variance

A normal map with stored slope variance is a good first choice for scratches and similar fine relief on hard surfaces. The mip chain then knows how rough the detail it averaged away was, and widens the highlight to match. In a comparison of six methods on metal panels (one game, UE 5.9), it had the lowest error against held-out views, at about the same GPU time as the other leading ones. Tiny moving highlights stayed difficult for all of them. Use geometry where a cut must show in the silhouette or shadow itself.

1. **Place the marks** where tools, fasteners, or sliding parts really touch. Vary pressure, width, and depth along a stroke: many shallow ones, a few deep.
2. **Bake at the part's physical scale.** Store signed tangent-space slopes in R and G, the change in roughness in B, and squared slope length in A. Check that the steepest cuts don't clip the encoding range.
3. **Use linear data** and average all four channels through the mip chain. Confirm the cooked texture keeps its alpha and that the tangent basis follows the part.
4. **In the shader**, rebuild the normal from the filtered slopes `s`, and compute the variance in decoded units:

   `variance = max(0, mean(dot(s, s)) - dot(mean(s), mean(s)))`

   The first term is the filtered A channel and the second comes from filtered R and G. Widen the roughness with it and tune the response for the finish.

What to look for: single marks separate under a moving light at inspection distance; no shimmer, vanishing highlight, or visible repetition in motion at play speed. Changes to scale, coating, filtering, resolution, or upscaler can each break it again.
