# Obsidian TaskNotes Task View

How to rebuild my main task view in Obsidian: one list of every open task grouped by priority, with shopping, archived and excluded tasks filtered out, plus a separate shopping list. I also filter out recurring tasks, but that part is optional (see [What each filter does](#what-each-filter-does)).

The vault itself is private. This page holds only the pieces needed to recreate the view. The agenda and calendar views are TaskNotes' generated defaults, so they aren't covered here.

## Prerequisites

- Obsidian with the core **Bases** plugin enabled.
- The [TaskNotes](https://tasknotes.dev/) community plugin.

TaskNotes defaults this setup relies on, so there is nothing to configure:

- Tasks are tagged `task` and stored in `TaskNotes/Tasks/`.
- The plugin generates the default `.base` files and supplies the `isRecurring` formula and the `tasknotesTaskList` view type.

## Tags

| Tag | Meaning | Set by |
|---|---|---|
| `task` | Marks a note as a task. | You, or TaskNotes on creation |
| `shopping` | Shopping item. Hidden from the main list, shown in Shopping. | You |
| `excluded` | Manual opt-out. Hides a task from the main list. | You |
| `archived` | Task was archived. | TaskNotes, automatically |

## The base file

Create `TaskNotes/Views/tasks-default.base` with this content. It is a minimal version: the TaskNotes-generated file also defines about 40 extra formulas, but these two views only need `isRecurring`.

```yaml
filters:
  and:
    - file.hasTag("task")
formulas:
  isRecurring: recurrence && !recurrence.isEmpty()
views:
  - type: tasknotesTaskList
    name: Tasks
    filters:
      and:
        - '!file.tags.contains("shopping")'
        - '!file.hasTag("archived")'
        - '!file.tags.contains("excluded")'
        - status != "done"
        - formula.isRecurring != true
    groupBy:
      property: priority
      direction: ASC
    order:
      - status
      - priority
      - due
      - scheduled
      - projects
      - contexts
      - file.tags
      - blockedBy
      - file.name
      - recurrence
      - complete_instances
      - file.tasks
    sort:
      - property: tasknotes_manual_order
        direction: DESC
      - property: priority
        direction: ASC
      - property: status
        direction: DESC
    enableSearch: false
  - type: tasknotesTaskList
    name: Shopping
    filters:
      and:
        - file.hasTag("shopping")
        - status != "done"
    groupBy:
      property: priority
      direction: ASC
    order:
      - status
      - priority
      - formula.Untitled
    sort:
      - property: priority
        direction: ASC
    formulas:
      Untitled: ""
```

Open the file in Obsidian and pick **Tasks** or **Shopping** from the view switcher.

## What each filter does

| Filter | Effect |
|---|---|
| `file.hasTag("task")` (top level) | Applies to every view in the file. Only task notes appear. |
| `!file.tags.contains("shopping")` | Shopping items stay out of the main list. |
| `!file.hasTag("archived")` | Archived tasks drop out. |
| `!file.tags.contains("excluded")` | Tasks you tag `excluded` drop out. |
| `status != "done"` | A task leaves the list the moment it is marked complete. |
| `formula.isRecurring != true` | Recurring tasks drop out. **Optional.** I filter them out and use the agenda and calendar views to see them. Leaving this line out is fine, and I ran it that way initially. |

## Troubleshooting

- **A task is missing from Tasks:** check it has the `task` tag, isn't tagged `shopping`, `archived` or `excluded`, isn't `done`, and (if you kept the optional recurring filter) has no `recurrence`.
- **`formula.isRecurring` errors:** the formula must be defined under `formulas:` in the same file. A view filter can't use it otherwise.
