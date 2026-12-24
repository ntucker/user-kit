<!-- Generated from packs.json by scripts/build_claude_plugin.py. Do not edit. -->
# user-kit-web

Web app skills for user-kit: React 19.2 and 19.3 APIs, agent-friendly design systems, and REST API design for Reactive Data Client.

Part of [user-kit](https://github.com/ntucker/user-kit). Install it once per machine:

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install user-kit-web@user-kit --scope user
```

It is on wherever it is installed. A project that doesn't need it turns it off in its own settings.

Claude Code, in the project's `.claude/settings.json`:

```json
{
  "enabledPlugins": { "user-kit-web@user-kit": false }
}
```

Add `"user-kit-web@synced": false` too if the pack is also synced from your claude.ai account. Claude Code applies project settings only in a folder it trusts; [user-kit's README](https://github.com/ntucker/user-kit#skill-packs-choose-skills-per-project) shows how to turn the pack off where it doesn't.

Grok Build terminal, in the project's `.grok/config.toml`:

```toml
[plugins]
disabled = ["user-kit-web"]
```

| Skill | Description |
| --- | --- |
| `agent-friendly-design-systems` | Design and review design systems and component library APIs so AI agents use them correctly without seeing the rendered result. Use when designing, reviewing, or evolving a component library or design system, its variant and prop APIs, layout primitives, or design tokens, especially when agents are among its consumers or keep misusing it. |
| `react-19-2` | React 19.2 APIs that replace legacy patterns: &lt;Activity&gt;, useEffectEvent, cacheSignal, Performance Tracks, and prerender/resume. Applies to React projects that may be on 19.2+ (the skill checks). Use when hidden UI should come back as the user left it (tabs, drawers, modals, wizards, form drafts, video or map instances), when prefetching the next view, when an Effect reconnects, resubscribes, or reads stale values or needs an exhaustive-deps disable or latest-ref hack, when aborting Server Component work, for slow or cascading renders or static-shell SSR or partial pre-rendering, and when upgrading from a version below 19.2, even if the user never names these APIs. |
| `react-19-3` | React 19.3 APIs that replace libraries and workarounds: &lt;ViewTransition&gt; and addTransitionType, Fragment refs, and use(browser()). Applies to React projects that may be on 19.3+ (the skill checks). Use whenever UI animates (enter/exit, list changes, shared-element morphs, page or tab transitions, theme switches, content pop-in), when code needs listeners, observers, focus, scroll, or measurement on children without a wrapper div, in-view or impression tracking, or when browser-only values (window, localStorage, timezone, matchMedia) are read during SSR, on a hydration mismatch, and when upgrading to 19.3, even if the user never names these APIs. Prefer them over animation libraries, typeof window checks, mounted flags, and ssr:false. |
| `rest-api-design-dataclient` | Design REST API responses that Reactive Data Client can cache normalized and update atomically and optimistically, without extra round trips. Use when designing or reviewing backend endpoints, API contracts, or response shapes that a Reactive Data Client (@data-client) app consumes, even from a backend-only repo, or when such an app must refetch after a mutation to stay consistent. |
