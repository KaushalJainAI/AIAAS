# Page redesign plan

**Status:** proposed 2026-12-22. Nothing built. Mockup:
`better-n8n-frontend/docs/page-redesign-mockup.html` (open it in a browser).

Based on opening every signed-in page at 1440 × 900, and ten of them at
390 × 844, against a copy of the dev database (dark theme only). It follows
`UX_OVERHAUL_PLAN.md` (navigation, touch sizes; built) and does not repeat it.
`UI_REDESIGN_PLAN.md` said "structure stays, the look changes"; for the pages
below this plan changes the structure, so it replaces that rule there.

## 1. What is wrong, in one paragraph

Most pages show **what the system contains** instead of **what the person came
to do**. Opening an agent shows a settings form, not its work. Activity lists
runs without saying what each run was about. Tools lists all 164 tools, open.
Connections gives most of its space to things that cannot be connected. The
colours and type are fine; the order and amount of information are not.

## 2. Five rules for every page

1. **One question per page**, answered above the fold (the table in §3).
2. **One filled button per page.** Repeated row actions are outlined.
3. **What you have comes before what you could add.** Catalogues are second.
4. **Long groups start closed**, with a count. No page opens longer than about
   two screens, except a list the person asked for.
5. **Every row says what it was about**, in the person's words, not only which
   agent or tool made it.

## 3. Page by page

Size is measured on the dev account: controls on the page, and scroll height.

| Page | The question it should answer | Today | Verdict |
|---|---|---|---|
| Agent (`/agents/:id`) | How is this agent doing? | A settings form with 8 header buttons and Save twice | **Rebuild** |
| Activity (`/runs`) | What needs me, what happened? | "Now" is blank when idle; History rows look identical | **Rebuild** |
| Connections | What can my assistant reach? | 24 of 34 cards are "Coming soon"; 2,585 px | **Rebuild** |
| Tools | What is my assistant allowed to do? | 224 controls, 12,305 px, every group open | **Rebuild** |
| Evals | Can I trust my agents? | Opens on a 6,394 px queue; crashed runs fill the top, with only "Dismiss" | **Rebuild** |
| My agents | Which agent do I want? | Every card has a filled Run; the first letter of `[Bench] …` gives icons like `[O` | Improve |
| Explore | Which ready-made agent fits my job? | 57 controls, 5,731 px; packs and their members both shown in full | Improve |
| Settings | Where do I change X? | General mixes 10 unrelated settings; the Billing item opens a page titled "Usage"; Insights shows its title twice | Improve |
| Profile | Who am I signed in as? | Repeats Settings → Account | Merge into Settings |
| Studio | Make an image, video or audio clip | "Studio" is the tab, the title and one of two modes | Improve |
| Keys | Are my keys working? | One full-width card per key; the same warning three times | Improve |
| Skills | What instructions can my agents follow? | Clear; "Not used yet" under every row | Small fix |
| Ask | What do you want done? | Good. The set-up card pushes recent chats down | Small fix |
| Files, Apps, Team knowledge | – | Good | Small fix |
| Schedules, Dashboards, Pages | – | Fine when full; the empty pages teach little | Small fix |

## 4. The five rebuilds

### 4.1 Agent page: its work first, its settings second

`/agents/:id` gets tabs: **Overview · Runs · Schedule · Settings**.

- **Header:** name, status, one-line summary. One filled button, **Run**.
  Share, Duplicate, Archive, Delete and Reset move to a "More" menu; Delete
  stops being a red button beside Save.
- **Overview:** last result, next scheduled run, success rate, spend; the last
  five runs with their task; "What it can use" in plain words.
- **Settings:** today's builder, unchanged inside, both views kept. Save appears
  once, in the bottom bar, and only when something has changed.
- **Change history** starts folded to "Created with N settings" and shows labels
  ("Approval: Never asks"), not field names (`autonomy → full`).

Links that must reach the form (`explainRunError`'s "Raise the time limit",
"Change the cap") move to `?tab=settings` in the same change, or they break.

Data: agent detail, `/api/logs/executions/?workflow_id=`, triggers. All exist.

### 4.2 Activity: one page that is never blank

- Tabs become **Overview · Planned · History · Files**; `?tab=now` still works.
- **Overview** stacks Needs you, Running, Next up (3) and Finished today (5).
  An empty section is one quiet line.
- **History rows lead with the task**, with the agent's name below it.
- Runs started by another agent fold under their parent as "+12 helper runs".
- "Clear failed" and "Clear older than" move into a "Clean up" menu, away from
  the filters.

Needs a backend change (B-1, B-2 in §6).

### 4.3 Connections: yours, then available, then coming

- **Connected** first: account name, health, and Manage.
- **Available**: only what can be connected now, one Connect button each. The
  on/off switch appears only after connecting. Today an unconnected Gmail shows
  a switch that is *on* beside "Not connected".
- **Coming soon**: one closed row, "24 more on the way", opening to a compact
  name list. The long notice repeated on each card goes.
- Slack is a "Coming soon" card *and* works under Messaging further down. Show
  one Slack row that opens the working route.
- **Keys** becomes a compact table on the same page pattern: name, service,
  state, last checked, Verify. One warning, not three.

### 4.4 Tools: groups, not 164 switches

- One row per group (28 today): what it lets the assistant do, "4 on", and a
  switch. Opening a row shows its tools.
- Sort groups under four headings: **Reads things**, **Changes your files**,
  **Contacts people**, **Runs code**. The remainder (System, Internal, Artifacts,
  Vision, Chat & Memory) sits closed under "Built in".
- Search opens the groups that match.
- "My tools" and "Shared by others" become one "Custom tools" row while empty.

### 4.5 Evals: a verdict, then the queue

- Opens on a **scorecard**: one row per agent with its latest pass rate, the
  change since the previous run, and "Needs you: 3".
- **Crashed runs leave the review queue.** They go to one line, "18 results
  could not be graded", with "Dismiss all". Today each is a full card showing a
  raw database error. On the dev account 18 of the 48 waiting items are crashed
  runs, and they fill the top of the list. The tab's badge says 25; show the
  true total.
- Review shows one case at a time: task, answer, the grader's reason, then
  Agree / Disagree, with keyboard shortcuts.
- Starter datasets move into the "New suite" dialog.
- Quality hides sections with nothing recorded.

## 5. Smaller improvements

- **Generating card** (`ImagineGlobalTracker.tsx`): it sits over the chat Send
  button on desktop and phone, and over Save in the phone builder. It has no
  close button, and a video may render for up to 120 minutes. Make it a line in
  the sidebar (desktop) and a dot on Activity (phone). **Do this first.**
- **My agents:** outlined Run; icon from the first *letter* of the name; hide
  "Draft" (the builder itself says Draft runs exactly like Active).
- **Explore:** a pack is one card; opening it shows its members. "Popular"
  first, then packs by job. The three-line install note moves to the dialog.
- **Settings:** split General into *Assistant* (model, effort, approval,
  language, voice) and *Workspace* (name, timezone, model catalogue, fallback).
  Merge Billing and Insights into **Usage**. Profile becomes Settings → Account;
  `/profile` redirects.
- **Credits:** Profile and Billing show "98 credits", the sidebar shows rupees.
  Show rupees everywhere people see money and explain credits only in Usage.
- **Studio:** name the two modes **Describe it** and **Set it up yourself**;
  drop the second title row.
- **Team knowledge:** the "Import from a document" button's text overflows its
  box; the filters "Just mine" and "Only mine" say almost the same thing.
- **Ask:** collapse "Get set up" to one line once two of three steps are done.
- **Empty Dashboards, Pages, Schedules:** one example and one button that opens
  chat with the prompt filled in.
- **New agent:** centre the form, add three example jobs, and offer a template.
- **Small text:** `text-[10px]` / `text-[11px]` appears on 340 lines. Set 12 px
  as the floor and add a lint rule.

## 6. Backend changes (small, additive, no schema change)

| Id | Change | Why |
|---|---|---|
| B-1 | `_execution_row` (`logs/queries.py`) also returns `task`: a short excerpt of the task already stored in `ExecutionLog.input_data['goal']` (present on all 423 dev runs) | History rows can say what the run was about |
| B-2 | `ExecutionListFilterSerializer` takes `top_level=true` (`depth=0`); rows gain `helper_runs` | Folding helper runs |
| B-3 | Bulk dismiss for eval results that errored | "Dismiss all" |

B-1 and B-2 must keep the list fast: excerpt in Python from a capped page, and
count helpers in one query for the page. Each needs its `API.md` row and
`python contract/sync_contract.py`. Old runs can lose stored detail after
`RUN_DETAIL_RETENTION_DAYS`; with no task, the row falls back to the agent name.

## 7. Order of work

One branch per phase off `develop`; each can ship alone.

| Phase | What | Why here |
|---|---|---|
| 1 | Generating card, Team button, agent icons, duplicate titles, one filled button | Visible faults, small diffs |
| 2 | Activity + B-1, B-2 | Used daily; the agent page reuses its rows |
| 3 | Agent page | Biggest gain; needs phase 2's run rows |
| 4 | Connections and Keys | First thing a new account meets |
| 5 | Tools | Self-contained |
| 6 | Evals + B-3 | Fewest users |
| 7 | Settings, Usage, Profile, Explore, Studio, empty pages | Tidy-up |

The mobile app copies the web's look and wording. Phases 2, 3 and 7 each need a
matching note in `MOBILE_APP_PLAN.md`.

## 8. How we know it worked

- Checked at 390 × 844 and 1440 × 900, in light **and** dark.
- No page except lists and Explore opens taller than two screens on the dev account.
- Nothing floats over Send or Save.
- From `/agents`, the last result of an agent is one click away.
- In History, two runs of the same agent with different tasks look different.
- Existing deep links (`?run=`, `?agent=`, `?tab=`, `/profile`) still land right.
- Only the tests for the changed pages, plus `mobile-layout.spec.ts`.

## 9. Decisions for the owner

1. **Agent page opens on Overview, not Settings.** Recommended: yes.
2. **Hide "Coming soon" connectors behind one row.** Recommended: yes.
3. **Rupees everywhere, credits only in Usage.** Recommended: yes.

## 10. Not checked

Light theme, 1920 px, guest and signed-out pages, the full-screen app editors,
an opened run's detail, and any page while an agent is running.
