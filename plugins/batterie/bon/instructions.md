# bon: a to-do list that lives with the project

Some projects keep a *board* in a `.bon/` folder: what's wanted, the steps, and notes from earlier sessions. The start of the session shows it if there is one.

- **There's a board, and you're about to work on the project:** load the `open` skill first, and before any `bon` command. It covers the notes left for you and how to keep the board true. Put plans on the board rather than in a plan file (`lay-out` skill).
- **There's no board:** just do what's asked, and don't bring bon up. If the user wants work tracked or picked up another day, `lay-out` starts one.
- **They're wrapping up, or want to carry on later:** the `close` skill.
- **A greeting, a question or a small fix needs none of this.** If a skill or command here is refused, carry on without it, and mention it only if it stopped you doing what was asked.
- When a commit does work that's on the board, put the item's id in the message: `Fix the closing time (shop-bamuti)`. bon commits and pushes the board itself.
