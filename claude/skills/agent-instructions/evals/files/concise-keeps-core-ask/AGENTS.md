# AGENTS.md

## Releases

Releases are an important part of our workflow and should be handled with care. We use changesets to manage versions. Every change to a published package under packages/ needs a changeset file, because CI blocks the release without one. Note that `yarn changeset` is interactive and hangs in agent shells, so write the file in .changeset/ by hand instead. The core packages are version-linked, which means bumping one bumps all of them, so never give core packages different bump levels. Changesets is a popular tool used by many monorepos and generates changelogs automatically.
