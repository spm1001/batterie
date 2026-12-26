---
name: lay-out
description: >
  Plans work that will take several sessions, and saves it on a bon board so any session can
  pick it up. Use instead of plan mode for that. Triggers on 'plan this', 'break this down',
  'keep track of this', 'how should we approach', 'it'll take a few evenings'.
allowed-tools: [Read, Glob, Grep, Bash, Edit, Write, Agent, AskUserQuestion]
---

# Lay out the work

The plan goes on the project's board, where the next session will find it and tick things off. There's no separate plan file.

For something you'll finish today, just do it.

**Save the plan before you ask about it.** The user may answer tomorrow, or in another chat, and a plan that's only in this conversation is lost. Where you need a decision, make the sensible assumption, write it down as one, and make settling it the first action. Hold off only if the answer would change the whole shape.

## 1. Look first

Read the code or documents, `CLAUDE.md`, and `understanding.md` if there is one. Run `bon list`, in case it's already there. If there's no board, `bon init` starts one: tell the user it's a `.bon` folder in the project.

Before your first `bon new`, read `references/commands.md` in the `open` skill, next to this one.

## 2. Write down what applies to all of it

This goes in `understanding.md` (the existing one, or `.bon/understanding.md`): decisions and why, limits you found, what you're not doing, and what you've assumed, marked as assumed. If it only matters to one step, put it in that step's "how". For a small plan, a few lines will do.

## 3. Outcomes, then actions

**Outcomes** are the results, in order. Read one after another, their titles should tell the story:

> 1. A repair request sent to the shop is kept safely
> 2. Customers can ask for a repair from the website
> 3. The shop answers every request

**Actions** are the steps under each. Someone starting cold should be able to do one from its text and `understanding.md`. Name files and lines instead of pasting code, and number the steps in "what".

- Use `waiting_for`, with the other item's id and nothing else, where one thing really can't start before another. Order alone doesn't need it.
- Two or three outcomes are plenty for a few evenings' work. Break down the near ones, and leave the far ones as outcomes.
- Add them one at a time.

For a big or risky plan, give the hardest action to a fresh agent, with only its `bon show` text and the path to `understanding.md`, and ask what it would need to know before starting. Fill those gaps.

## 4. Show it

Write the plan in your reply: the outcomes, their actions, and which comes first. Then:

- **What you assumed**, and what changes if it's wrong. Ask only the few questions that matter, and change the board when they answer.
- **For something big**, ask: "What would tell you this had gone wrong, even if every step was ticked?" Save their answer word for word as the outcome's `badly`. Never fill it in yourself: it's there to catch what you'd miss.
- **How to pick it up:** open Claude in this folder and ask what's next.
- **A new board is only on this computer** until `.bon/` is committed. Offer to do that. After the first time, bon commits its own changes, and pushes them if the branch has a remote.
