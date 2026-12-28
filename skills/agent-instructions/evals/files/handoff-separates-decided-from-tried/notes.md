PR #12 (dark-mode) open, CI green on the last push.
User decided: colors come from theme tokens in src/theme/tokens.ts, never hard-coded.
Tried: CSS media query prefers-color-scheme in App.css -> broke the native build ("Unexpected token @media" in metro): metro bundles App.css for native and cannot parse @media. Reverted.
Verified: web screenshots light/dark match the mockup (checked by hand).
Not done: icons in src/icons/ still use #000; user hasn't said whether icons should follow the theme.
Explored, not decided: a ThemeProvider context vs reading tokens directly.
