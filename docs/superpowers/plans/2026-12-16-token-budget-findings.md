# Mid-run warning: findings

Run on 16 December 2026 with Claude Code 2.1.346, once with a foreground agent and once with a background agent.

1. **Does `PostToolUse` inside an agent carry `agent_id`?** Yes, in both modes.
2. **Is the agent's transcript up to date then?** Nearly. It is one step behind, so a warning can come one step late.
3. **Did the agent stop early and report what was left?** Yes, in both modes. It read three of six files, then listed the other three as not done.
4. **At `SubagentStop`, does the count match the finished transcript?** Yes: 4 steps and the same output tokens (945 and 607).
5. **Which main event comes first after a background agent stops?** `UserPromptSubmit`, so its receipt arrives together with the news that it finished.

Decision: continue as planned. The step-limit fallback isn't needed.
