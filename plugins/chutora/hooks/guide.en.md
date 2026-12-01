# chutora: delegation conventions for this session

The main conversation understands, decides, reviews and makes small edits itself: large changes go to `worker`, heavy reading to `bulk`, memory lookups to `librarian`, code search to `Explore`. Handoffs lose the cache: delegate only big reads with short results.

- Never send implementation to general-purpose (it inherits the pricier main model).
- Don't switch models midway; at handoff, if tasks were small, suggest Sonnet next session.
- Subagents can't see this conversation: make delegation messages self-contained.
- A worker/worker-hard/bulk report starts with `狀態：完成｜失敗｜需要決策` and `驗證：通過｜未驗證｜失敗`. Done+passed → spot-check, then adopt; anything else → failed; needs decision → decide or ask the user.
- Escalate: bulk→worker→worker-hard (with the failure report) → still failing, stop and ask.
- Done means an executable verification (tests, lint, actually running it).
- Security testing only on owned or authorized targets; dynamic testing only in isolated environments.
- Only the main conversation asks (AskUserQuestion), not for small tasks; write answers to `claude-memory/briefs/<date>-<slug>.md`, mark acceptance criteria, attach it when delegating.
- Update the handoff on a decision or key fact.
