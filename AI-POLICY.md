# AI policy

This policy covers every EnhancedGodotProject repository: EnhancedGodotProject, EGP-Engine, EGP-GDE, EGP-CPP, EGP-Docs and EGP-Website.

AI tools are welcome. They can write code, tests and documentation, and they can open pull requests. We hold that work to the same standard as any other contribution, and we ask everyone to be respectful of maintainers, reviewers and the upstream projects we build on.

## Rules for AI-assisted contributions

1. **Make it useful.** Every AI-assisted commit must be a real fix, feature, test or documentation improvement with a clear purpose. Do not submit churn: bulk reformatting, mass renames, speculative refactors, generated filler or changes nobody asked for.
2. **A human reviews every line.** A maintainer reads and reviews each line of an AI-assisted change before it is merged. Nothing merges on an AI's say-so, and automated checks do not replace that review.
3. **The contributor is responsible.** If you submit a change, you own it, whoever or whatever wrote it. You must understand it, be able to explain it, and fix it when review finds a problem.
4. **Disclose AI assistance.** Say in the pull request how AI was used. Mark AI-assisted commits with a trailer such as `Co-Authored-By: <tool name> <address>` or `Assisted-by: <tool name>`.
5. **Same rules as everyone else.** AI-assisted changes go through the same tests, review, licensing and conduct rules as any contribution:
   - Only submit code you have the right to contribute under the repository's license.
   - Keep third-party notices intact.
   - Never paste in code whose origin or license you cannot establish.
6. **Keep it small and reviewable.** Prefer focused pull requests that one person can review carefully. Split large changes.
7. **Respect upstream.** EGP follows Godot closely (see [UPSTREAM-SYNC.md](UPSTREAM-SYNC.md)). Changes to upstream files should be minimal, so syncing stays clean. Fixes that also apply to Godot are best proposed upstream too, following Godot's own contribution and AI-disclosure rules.

## For maintainers

- Review AI-assisted pull requests line by line, as you would any other.
- Ask for missing disclosure, missing tests or an explanation before merging.
- Close pull requests that are churn, that the submitter cannot explain, or that ignore this policy. Do it politely.

Questions about this policy can be raised in an issue on [EnhancedGodotProject](https://github.com/ZSG-Studios/EnhancedGodotProject).
