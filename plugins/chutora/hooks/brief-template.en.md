# <One-line goal>

<!-- Brief template: the main conversation fills it in before delegating, saves it as
     claude-memory/briefs/<date>-<slug>.md, and attaches the path when delegating.
     The point is that the executor doesn't have to think: every section saves executor exploration,
     main-conversation review, or rework. If the brief is longer than the code change, do it yourself. -->

## Done looks like
- What the user sees / can do afterwards (1-3 points)

## Scope
- Change: path:line — what
- Don't touch: path — why

## Known facts (don't re-check)
- e.g. the setting is read at a.py:42; caching was ruled out

## Acceptance (run in order; all must pass)
```bash
python3 -m unittest tests.test_x -q
```
- Expected: OK, and ...

## Forks (stop and report `狀態：需要決策`)
- Files outside the scope also need changing → stop
- A test's expected value must change to pass → stop

## Budget
- Read more than 8 files without starting the change → stop and report (the brief is unclear)
