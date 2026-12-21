# Working in this repo

## Subagents
Five subagents live in `.claude/agents/`: **researcher**, **reviewer**, **tester**, **simplifier** and **debugger**. When a step below names one, use that subagent.

## Small tweaks
For small changes (wording, styling, a one-line fix, a small adjustment):
1. Make the change.
2. Test it quickly yourself. Don't run the full workflow.

## Full workflow
Use this only for **new features**, or when the user says **"done"**:
1. **Research:** use the researcher to check official docs and best practices.
2. **Build:** write the code.
3. **Review:** use the reviewer on the changes. Fix every Critical and High issue.
4. **Test:** use the tester to confirm everything works.
5. **Debug, if needed:** if anything is broken, use the debugger, then run the tester again.
6. **Simplify:** once everything passes, use the simplifier, then run the tester one more time.
7. **Commit.**

When the user says "done" after a series of small tweaks, start at step 3 (Review), since the code is already built.
