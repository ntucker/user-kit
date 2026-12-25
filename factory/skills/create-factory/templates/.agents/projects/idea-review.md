# Idea review

For work nobody asked for, where `PROJECTS.md` names a model for the idea review. A small fix or
cleanup of approved work isn't an idea ("Follow-ups").

1. The worker that has the idea queues it with `approval: needed` and an event wait "idea review".
   The brief says what the user of the product gains, what it costs, and how anyone could tell
   that it worked.
2. The same worker has a subagent on that model argue against the idea from `GOALS.md`, the current
   product and the brief alone. It answers pass or fail with its reasons, or refines the idea; a refined idea is
   reviewed again.
3. On a pass, remove the event wait: the item is ready. After three reviews without a pass, replace the
   event wait with a decision wait that asks the person, or drop the idea.
4. The finished PR waits for the person. Show them what changed on a decision card, before and after.
   When they approve, there or earlier, set `approval` to the link of their message; it is part of the
   contract the last reviewer gets.
