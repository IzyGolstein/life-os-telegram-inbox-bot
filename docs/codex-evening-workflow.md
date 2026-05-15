# Codex Evening Workflow

Use this workflow when processing `life-os-telegram-inbox`.

## Inputs

- `life-os-telegram-inbox/queue/`
- `life-os-telegram-inbox/raw/`
- `life-os/02_projects/`
- `life-os/04_resources/`
- `life-os/07_tasks/`

## Steps

1. Pull latest changes in both repositories.
2. List new `queue/**/summary.md` files.
3. For each item, read `summary.md`, sibling `metadata.json`, text, caption, and raw path.
4. Open raw media only when the summary is insufficient.
5. Classify the item:
   - `question`
   - `research_idea`
   - `business_idea`
   - `project_note`
   - `task`
   - `discard`
6. Propose whether it belongs to:
   - a new project;
   - an existing project;
   - resources;
   - tasks;
   - archive/discard.
7. Ask for confirmation before writing into `life-os`.
8. After confirmation, write structured Markdown into the selected place in `life-os`.
9. Move the inbox item from `queue/` and `raw/` to `processed/YYYY-MM-DD/<item_id>/`.
10. Commit `life-os`.
11. Commit `life-os-telegram-inbox`.

## Prompt

```text
Process today's Telegram inbox.

Repositories:
- life-os-telegram-inbox contains raw captures in queue/ and raw/.
- life-os contains curated projects, notes, tasks, resources, and decisions.

Rules:
- Do not put raw media into life-os unless I explicitly approve.
- Read summaries first.
- Use metadata.json for Telegram ids, media_group_id, reply/forward/edit context, entities, and media details.
- Open raw files only when needed.
- Classify each item as question, research idea, business idea, project note, task, or discard.
- For each non-discard item, suggest whether it belongs to a new project or an existing project.
- Ask me to confirm placement before writing final notes.
- After processing, move queue/raw items to processed/YYYY-MM-DD/<item_id>/ in the inbox repo.
- Commit both repositories with clear messages.
```
