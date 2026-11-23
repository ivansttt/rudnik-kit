---
name: rudnik-plan
description: Turn an idea for this project into open lines of PLAN.md, one feature a line, that Rudnik cuts into specs and builds. Use when asked to plan or break down features here; write a short design note first only when asked for one.
---
# Planning features for Rudnik

Rudnik has a model cut the first open line of PLAN.md on main into specs, then builds and lands them; it cuts the
next line once that cut ends, while those specs may still be building. The model reads the repository but is shown
only the line and the heading above it, and nobody answers it at once: each line says its whole feature.

1. Read the code and PLAN.md. Ask the user only what the code cannot answer: all questions at once, each with
   the answer you recommend.
2. Only when the user asks for a design first: write `docs/design.md` before any line, at most 40 lines, with
   `## Goal` (who it is for, what it lets them do), `## Decisions` (one plain sentence each) and
   `## Out of scope`. Change it until the user says it is right.
3. Cut the idea into features: each a result a user can see or a test can check, small enough for one to three
   specs. Order them so that a line needs only lines above it, and name in a line the feature it needs (`on the
   shared link`): a line is cut before the one above it lands, and the named need lets its specs wait for those.
4. On main and up to date (`git checkout main && git pull --ff-only origin main`), append one line per feature
   to PLAN.md, under a `## <area>` heading when there are several areas:

       ## Sharing
       - [ ] a signed-in user shares a list by a link that opens it read-only
       - [ ] a shared link stops working once its owner turns sharing off

   A line starts with `- [ ] ` and is one sentence: the result, not the steps. No line break inside it, no
   nested box, no `<!-- -->` comment. A line that needs the design note names it: `(docs/design.md)`.
5. Show the lines. On the user's yes, commit them on main and push:
   `git add PLAN.md && git commit -m 'plan: <the idea>' && git push origin main` (add docs/design.md too).

What Rudnik does with a line:
- A line that starts `- [ ] ` with words after it is open; Rudnik cuts open lines top to bottom, one at a time.
- A cut line gets `<!-- spec <names> -->` at its end: the mark that it is done. Leave it.
- A line Rudnik cannot cut alone gets a `<!-- rudnik asks: ... -->` line under it, and the lines below it are cut
  meanwhile. Answer on the board page, or rewrite the line and delete the question line.
- A line too wide to cut comes back as a question to narrow or split it: one feature a line avoids that.
- For one exact change rather than a feature, write a spec with the rudnik-spec skill and `rudnik push` it.
