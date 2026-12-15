# Agent panel: how it is built and what phase 1 wires up

The mixer's co-pilot panel (`mixer-ui/web/js/copilot.js`) is the agent panel. It follows the agentic-UI patterns that
have settled in 2025 and 2026 (intent preview before action, visible steps, a stated reason per action, an action log
with undo, and an autonomy dial the person sets; see Smashing Magazine, "Designing For Agentic AI: Practical UX
Patterns For Control, Consent, And Accountability", Feb 2026).

## The parts

| Part | Where | What it does |
|---|---|---|
| Autonomy dial | `copilot.js` (`MODES`, `copilot.mode`) | Suggest (reads only), Review (changes staged as a change set), Ask (default; danger commands ask), Auto (no asks). |
| Change set | `copilot.js` (`changeCard`, `applyChanges`, `copilot.apply`, `copilot.discard`) | In Review, every write is staged with its reason. The person unticks what they don't want and applies; the set is one undo group. The agent is told what was applied with the person's next message. |
| Steps checklist | `copilot.js` (`steps` tool) | The agent's own plan for the request, redrawn as it ticks steps off. |
| Reasons | `run_command {why}` | Each change carries one line the person reads, in the step line, the danger ask and the change set. |
| Whole-project context | `mixer-ui/api/agentctx.py`, `project_files` tool, `mixer_context {include: ['files']}` | Plan sheet, direction documents, research notes, presets by kind, `STATUS.md`, the latest `reports/ci_report.json` failing and warning rows. Read-only; `.md` and `.json` inside the project only; long files in parts. |
| Command adapter | `mixer-ui/web/js/agentbridge.js` | The only way the panel reaches the page's commands: `has`, `list`, `groups`, `describe`, `run`, `isWrite`. |
| Model backend | `mixer-ui/api/copilot.py` (unchanged) | Any OpenAI-style service, Anthropic or Gemini; keys in the user's config folder, never in the repository. |

## What to wire up when the phase-1 command layer merges

Part of it is in: `wiring/paramcmds.js` serves `param.list/get/set`, `automation.lanes/get/set` and
`fx.list/insert/set/remove/move/bypass`, and the panel already uses them (they were taken off `PENDING`, and their read
names match `agentbridge.READS`). Still pending: `track.add/remove/duplicate/rename/move/color`, `send.add/remove` and
`automation.add_lane`.

Phase 1 of the Cubase-level freedom plan (item 1d, UI and JSON parity) adds a JSON command for every UI action. The
panel needs no change for that, because new commands register in `control.js` like every other command and the bridge
finds them. Two small edits finish the switch:

1. In `agentbridge.js`, empty `PENDING` (or delete the names phase 1 added). While a name is in `PENDING` and has no
   command, the bridge tells the agent to reach it through `ui.elements` + `ui.click` / `ui.set`.
2. If phase 1 adds read commands whose names do not end in one of the suffixes in `agentbridge.READS` (for example
   `param.describe`), add the suffix, so they are not staged as changes in Review mode. If it marks commands with an
   explicit `reads: true` flag instead, make `isWrite` use that flag and drop the regular expression.

If phase 1 also adds a command registry served by the server (a `GET /api/commands` list), point `list()` and
`describe()` at it; `run()` stays on `control.run`, so every change is still an undo step in the page.

## Tests

`tests/test_agent_panel.py`: `agentctx` sections, a long file in parts, path safety, and the page under the DOM
stand-in in Review mode (files read, checklist drawn, two changes staged with nothing changed, applied with one left
out, the set undone).
