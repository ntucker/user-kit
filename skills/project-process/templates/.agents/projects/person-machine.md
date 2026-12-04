# Person's machine

Work needing the person's PC (local tools) runs on GLADOS, a Windows PC: threads start a Remote
Control session (`start_remote_control`). Build Android from Windows, not WSL (no Android SDK or Java
there).

Android checks run a development build on GLADOS's one emulator: ask the other threads in your
project before using it. `expo prebuild --clean` drops `cmake.dir` from `android/local.properties`; put
`cmake.dir=C:/Program Files/CMake` back (forward slashes: the file drops single backslashes), or Gradle fails on Windows' path-length limit.

A release build (`gradlew assembleRelease` or `bundleRelease`) runs out of memory on GLADOS with the
defaults. Cap Metro's workers in `android/app/build.gradle` (`extraPackagerArgs = ["--max-workers",
"2"]` in the `react` block) and run Gradle with `--max-workers=1 -Dorg.gradle.parallel=false`.
`android/` is generated, so `expo prebuild --clean` drops the cap too: put it back, and never commit
`android/`.

Git on Windows has no GitHub sign-in there; WSL's `gh` does. To push from GLADOS, run
`git -c credential.helper='!gh auth git-credential' push` in WSL.

To put `main` on the person's phone, send the APK link in the repository's README: it needs no
PC or cable. Install over USB only a build of unmerged code.
