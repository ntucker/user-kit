# AGENTS.md

Build with `yarn build`; test with `yarn test`.

In `packages/silk-native`, animated values must be created with `useSharedValue`, never `useState`, or gestures drop frames. Its tests need `yarn test:native`.

The person merges every PR by hand. Run /simplify after every push.

Public API changes follow `API_POLICY.md`: every export needs a changeset that lists the new API and its options.
