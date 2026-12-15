# Tasks cog: internals

`§` numbers are sections of [DESIGN.md](../../DESIGN.md).

Full behaviour: `docs/README_tasks.md`. Classifier: `README_classifier.md` in the public `theruvial/AstraThought` repo (data and model stay local).

| Role | Channel (mcdungeons guild 1407601802827792525) | ID |
|---|---|---|
| Watched | #astra-feedback | `1568142915631325355` |
| Needs a person | #human-intervention | `1568329972928610546` |
| Task board | #todo | `1568332728573759621` |
| Personal boards | #todo-steve / -justin / -thea / -kathi | `1569493103033843822`, `1569493185946853517`, `1569493220151394517`, `1569493240896290816` |

- Each human message in #astra-feedback → classifier `127.0.0.1:13383` → split into pieces → `auto_task` / `review` / `auto_drop` each. The bot never loads the model (no PyTorch in the bot's Python).
- `auto_task` → wiki task via `/api/tasks` on the wiki backend, posted to #todo with Claim/Unclaim, In Progress, Done, Not a Task. `review` → #human-intervention with a thread and Is a task / Not a task. Every ruling is saved to `data/task_labels.jsonl` and `data/task_overrides.json` (this checkout; `TASKS_LABELS_PATH` / `TASKS_OVERRIDES_PATH`), and applies immediately: the cog re-decides each returned piece whose normalized text is in its overrides file (`auto_task`/`auto_drop`, trigger `human_override`; `Tasks._apply_overrides`, since 2026-12-12). Before that fix the cog relied on the service reading the same file, but the service reads its own `data/task_overrides.json` in the AstraThought checkout (env `TASK_OVERRIDES_PATH`, no S), so Discord rulings never took effect. The service's file still holds rulings made in the console's Decisions panel. Retrain after `RETRAIN_LABEL_COUNT` = 50 new labels (Thea trains it herself).
- Claiming moves the embed to the first claimer's personal channel (`PERSONAL_CHANNELS`: theruvial→thea, egami_rorrim→justin, _metronome→steve, kathi.exe→kathi); unclaim sends it back. Done deletes the message (fallback: grey it out).
- Every 5 minutes (`SYNC_MINUTES`) and on each change: rewrite `data/TODO.md` if changed, and delete #todo messages for tasks done on the wiki.
- Commands: `/task_add`, `/task_list`, `/task_start`, `/task_done`, `/task_edit`, `/task_delete`, `/todo` (mcdungeons only, ephemeral markdown file), `/task_stats`.
- Needs `WIKI_API_KEY`, the classifier running, and Manage Threads in #human-intervention.
- Model: SetFit `tasks-AstraThought-v2`; latest scores in the 2026-11-11 change-log entry. The service runs it on the CPU (since 2026-11-25, AstraThought branch `feat/classifier-on-cpu`; `ASTRATHOUGHT_DEVICE=cuda` puts it back on the GPU), leaving the GTX 1070 to the local LLMs. Training still uses the GPU.
