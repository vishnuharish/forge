# User Stories (As-Built Baseline)

Status: ✅ implemented · ⬜ backlog

## Epic E1 Build an app from a description
**US-1.1 ✅** As a Maker, I want to type an app idea on the home page and get a project, so that I can start building immediately.
- AC: A project is created with a name from my prompt; I land on the project page and the prompt is sent once (not again on reload).

**US-1.2 ✅** As a Maker, I want the agents to plan, code, build and fix the app without my help, so that I get a working preview.
- AC: The timeline shows Router, Planner, Architect, Coder, Reviewer (and Fixer if needed), Responder.
- AC: The build passes or I get a reply explaining the remaining errors after at most `MAX_FIX_ROUNDS` rounds.
- AC: A fix round that makes the build worse is undone and reported as a warning.

**US-1.3 ✅** As a Maker, I want my exact details (names, amounts, mock data) honoured, so that the app matches what I asked for.
- AC: Coder receives both the spec and the original request.

## Epic E2 Iterate by chatting
**US-2.1 ✅** As a Maker, I want follow-up messages to change only what's needed, so that my app isn't rewritten each time.
- AC: Existing files are edited with SEARCH/REPLACE diffs; whole-file rewrite only if a diff fails.

**US-2.2 ✅** As a Maker, I want edits to respect what the app is, so that "add mock data" fits a banking app rather than a to-do app.
- AC: Edits receive the stored spec and recent change requests.

**US-2.3 ✅** As a Maker, I want to ask questions about my app without changing files.

**US-2.4 ✅** As a Maker, I want to stop a run that's going the wrong way.

## Epic E3 Watch and inspect
**US-3.1 ✅** As a Maker, I want to watch code being typed live, and turn it off if I prefer.
**US-3.2 ✅** As a Maker, I want to see each change as a git commit with a readable message.
**US-3.3 ✅** As a Maker, I want to reload the page during a build and still see it progress.
**US-3.4 ✅** As a Maker, I want to view and hand-edit files in a code editor.
**US-3.5 ✅** As a Maker, I want to see the app's spec and the list of changes made since.
**US-3.6 ✅** As a Maker, I want to preview the app in desktop and mobile widths and open it in a new tab.
**US-3.7 ⬜** As a Maker, I want to roll back to a previous commit with one click.

## Epic E4 Configure models
**US-4.1 ✅** As a Tinkerer-Engineer, I want to pick a model per agent, so that cheap models do routing and strong models do coding.
**US-4.2 ✅** As a Tinkerer-Engineer, I want to list available models and test one, so that I know my servers are reachable.
**US-4.3 ✅** As a Tinkerer-Engineer, I want clear errors and logs when a model server is down or a run fails.

## Epic E5 Richer generated apps (backlog)
**US-5.1 ⬜** As a Maker, I want generated apps to have a backend (login, shared data), so that apps like a banking demo behave realistically.
- Note: three options identified (fake API layer / Node API in project / separate backend); not yet chosen.
