# App scaffold

The person's apps start from these choices. Each holds unless they say otherwise.

Ask with the rest in "Before starting":

- The look, as a short concept of the app's own.
- The platforms: web, Android, iOS, or any mix. Unanswered, assume web plus the phone platforms their computer can build.

And say what the idea needs that a public site with no server can't give (a server, accounts, shared data, a secret), and ask how they want it provided.

The scaffold's home screen shows the brand and the purpose, nothing more. `GOALS.md` also states the platforms.

## Choices

- **Platforms**: the ones the person chose, web first. What follows names a phone platform only where it differs.
- **Stack**: the latest Expo SDK with Expo Router and TypeScript; Yarn 4 through Corepack, with its release age gate left on.
- **Web**: a static export on GitHub Pages. Every push to `main` deploys, and every pull request gets its own preview. No server.
- **Phone builds**: every push to `main` also builds each phone platform. An Android APK is published at one release link that stays the same, which the README gives. How an iOS build is delivered is theirs to choose. The README's "Contributing with Claude" list ends with: "For checks on a phone, link your computer to the project."
- **Router**: `asyncRoutes` off, typed routes and the React Compiler on. Navigation runs in transitions, set in the entry file before the router loads; set later, the first page can hang while hydrating.
- **First render**: pre-rendered, so it reads no window size, color scheme, search params or suspended data.
- **Pages**: the export builds only the paths known at build time, so a page for anything else (a symbol, an id the person types or makes) takes it as a search param, read after the first render.
- **Browser-only libraries**: a library that needs the DOM (a chart, a board) runs in an Expo DOM component, so phones keep the feature.
- **State**: Reactive Data Client, on-device work included; no other state library. Its skills ship inside its packages: install `@data-client/react`, then follow the skill "data-client-setup" found in `node_modules/@data-client/core/skills`, which links and commits the rest.
- **UI**: Silk (`@reactive/silk-native`, the person's design system, from `reactive/silk`: installed from npm once it is published there, until then from tarballs built from that repo and committed). Themed from the look and never stock: light and dark are each a place in the concept. The brand is the app's own: colors, fonts, and a logo and icons drawn by a script.
- **UI rules**: explanations live in tooltips (a tap on a phone), not text blocks; a control that does nothing right now is shown disabled; icons over text labels; each area of a screen has one way to change what it shows; motion is springs, and gestures run on the UI thread.
- **Storage**: on an origin other sites share (a GitHub Pages project site), everything an app saves in the browser is named with the app's prefix, and a preview adds its own.
- **Checks**: format, lint, typecheck and tests, and a layout check that opens the exported site in a real browser at phone sizes (each page fits the screen, nothing is clipped or overlaps); all run in CI and before any task is called done.

## Workflows

The app's workflows come from this skill, so don't write them: add `--sets app,pages,android` to the command in "The process", leaving out `pages` when the web is not on GitHub Pages and `android` when there is no Android. That adds CI, the Pages deploy with previews, and the APK build. Write a workflow only for what no set covers (another host, iOS).

Read the added workflows for what they call, and leave them as they are: add the files a set adds to the formatter's ignore file. They need:

- Scripts `format:check`, `lint`, `typecheck`, `test`, and `check:layout <export folder> <screenshot folder>`, which serves the export under `PAGES_BASE_PATH` and opens it with Playwright.
- An app config that takes its base path from `PAGES_BASE_PATH` and sets `android.package`, and saved data named with `EXPO_PUBLIC_STORAGE_PREFIX` in front of the app's prefix.
- README sections "Web deploys" (the person sets Pages to deploy from the `gh-pages` branch once the first pull request has published a preview; previews and autoland wait on it, so the reply lists it among their steps) and "Android builds" (the APK's link, `<repository>/releases/download/android/<repo>.apk`, and that it is signed with Expo's public debug key).

## What the new `AGENTS.md` carries

Beyond what every factory's `AGENTS.md` has, it carries the choices above that later work must keep, and these:

- Expo changes with every SDK: before using an Expo or React Native API, read the docs for the installed major (`https://docs.expo.dev/versions/v<major>.0.0/`), or the package's types when the docs can't be reached.
- Add packages with `npx expo install`, which picks versions that match the SDK (`EXPO_OFFLINE=1` when Expo's servers can't be reached). Prefer Expo's own modules; no code or library that one of the app's platforms lacks.
- The native folders (`android/`, `ios/`) are generated and never committed: native behavior goes in the app config and config plugins.
- Tests sit beside the code and import `describe`, `it` and `expect` from `@jest/globals`.
- Generated assets (the logo and icons) change through their script, never by hand.

## What its process files add

- `PROJECTS.md`, "This repository": on GitHub Pages the PR preview is `<site URL>/pr-preview/pr-<N>/`, and it serves the head when the `github-actions[bot]` preview comment names the head and the latest Pages build (`GET /repos/<owner>/<repo>/pages/builds/latest`) is `built` from the tip of `gh-pages` (its `commit` is that branch's head). Another host gets its own address and signal.

## In the pull request

Screenshots of the exported site's home screen: desktop and phone widths, light and dark.
