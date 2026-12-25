# Idea review

For a worker's own idea, where `PROJECTS.md` names a model for the idea review: work that adds behavior
nobody asked for, whoever would build it. A fix, a cleanup or the rest of approved work isn't one.

1. Queue the idea with `approval: needed` and an event wait "idea review: <the idea>", since two ideas
   can share an item. The brief says what the user of the product gains, what it costs, and how anyone
   could tell that it worked.
2. Have a subagent on that model argue against the idea from `GOALS.md`, the current product and the
   brief alone. It passes or fails it with reasons, or refines it; a refined idea is reviewed again.
3. On a pass, remove that event wait. After three reviews without one, replace it with a decision wait
   that asks the person, or drop the idea.
4. The finished PR lands only after the person's yes: show them before and after on a decision card.
   When they approve, there or earlier in their own words, set `approval` to the link of their message,
   which is part of the contract the last reviewer gets.
