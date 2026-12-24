# StaleSteps

You follow a tutorial, step 4 fails, and you do not know why. Often the tutorial is simply old:
the function it uses was removed, or the package was abandoned. StaleSteps reads the tutorial,
checks its steps against what the projects ship today, and shows the proof for every step it flags.

**Status:** early version. It checks JavaScript and TypeScript tutorials, using npm packages and
files in public GitHub repositories. See [the scores](#score-it) before trusting it.

## Example

On 24 December 2026, it checked
[a chapter of a well-known React tutorial](https://github.com/verekia/js-stack-from-scratch/blob/68fdf20c078a6e97bcebfb2fa0bb70a13d2c9d30/tutorial/05-redux-immutable-fetch.md).
It read 10 steps and flagged 4:

| The tutorial says | The project says today |
| --- | --- |
| `import { createStore, combineReducers } from 'redux'` | "We recommend using the `configureStore` method" (types of redux) |
| `import { connect } from 'react-redux'` | "We recommend using the `useSelector` and `useDispatch` hooks instead" (types of react-redux) |
| `import { AppContainer } from 'react-hot-loader'` | "React-Hot-Loader is expected to be replaced by React Fast Refresh" (its README) |
| `import configureMockStore from 'redux-mock-store'` | "The Redux team does not recommend testing using this library" (its README) |

It could not settle one step, the default import of `redux-thunk`, and said so. It also missed one:
`fetchMock.restore()`, which no longer exists.

## What it says about each step

- **Still works:** the project's own files confirm it.
- **Works, but discouraged:** the project calls it deprecated, legacy or unmaintained.
- **No longer works:** what the step needs was removed.
- **Cannot be verified:** the files do not settle it.

## How it avoids making things up

1. The model lists the steps. Code drops any step that is not quoted from the tutorial.
2. The model picks a project, files and search terms. Code fetches the real files from npm or
   GitHub, along with the deprecation notice of the package.
3. The model gives a verdict with a quote. Code rejects the verdict when the quote is not in the
   passage, or when an alert quotes a sentence that does not say the step is outdated. It then
   looks elsewhere, up to three times, and otherwise answers "cannot be verified".
4. When a step still works, code looks for official warnings about it: the npm deprecation notice,
   `@deprecated` comments on the function in the types, and warnings in the README. The model must
   judge them before the step can be called fine. This check covers npm packages only.

A verified quote proves the text exists. It does not prove the model read it correctly, so a
person must confirm each flagged step.

StaleSteps never runs the tutorial. It can miss a step that fails for another reason.

## Run it

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), and a model endpoint that speaks the
OpenAI chat completions format. Set the first three variables listed in `.env.example`, then:

```
uv sync
uv run stalesteps https://example.org/some-tutorial
```

A Markdown file works too. Add `--json` for the full report, including each step of the agent.

### In a browser

You also need Node.js 22+ to build the page.

```
npm --prefix web ci
npm --prefix web run build
uv run stalesteps-web
```

Open http://127.0.0.1:8000 and give the address of a tutorial, or paste its text. Follow the
agent as it works, then confirm or dismiss each flagged step. Code writes a note for the
tutorial's author from the confirmed ones. Reviews are kept in `stalesteps.db`, a SQLite file
in the current directory.

The server has no accounts and only listens on your machine. Do not expose it: anyone who
reaches it can spend your model credits and make it fetch pages.

## See what the agent did

Set `FI_API_KEY` and `FI_SECRET_KEY` to send each review to
[Future AGI](https://futureagi.com) as one trace: every model call, every source read, and every
quote the code accepted or refused. Traces contain the text of the tutorials. Without the keys,
nothing is sent.

For a self-hosted Future AGI, also set `FI_BASE_URL`.

## Test it

```
uv run pytest            # no network, no key
uv run pytest -m live    # reads the real npm registry; model answers are scripted
```

## Score it

`evals/cases.json` holds 33 steps taken from real public tutorials, each annotated by hand with
the expected verdict and its evidence. Six are broken, 8 are discouraged, 13 still work, and 6
cannot be settled by the source, so the right answer is to abstain. Edit `evals/build_cases.py`,
then run it to regenerate the file.

```
uv run stalesteps-eval evals/cases.json --check-only   # checks the annotations, no key needed
uv run stalesteps-eval evals/cases.json                # scores the agent, needs a model
```

With the Future AGI keys set, each case also becomes a trace with a `verdict_correct` score.
When the model gives no usable answer, the case counts as a failure, never as a right abstention.

Results with `gemini-3.1-flash-lite`, recorded in `evals/scores/`:

| Steps | Right answers | False alerts |
| --- | --- | --- |
| `cases.json`, first version (22 December 2026) | 22 of 33 | 0 |
| `cases.json`, current version (24 December 2026) | 29 of 33 | 0 |
| `unseen.json`, first run, on steps never used before (22 December) | **9 of 13** | 0 |
| `unseen.json`, current version (24 December) | 10 of 13 | 0 |

The agent was changed by looking at `cases.json`, so 29 of 33 flatters it. The first run on
`unseen.json` is the fairest figure. It then led to a fix, so those steps are no longer unseen.
These sets are small: one step is worth 3 to 8 points.

All 7 current mistakes are abstentions: the agent answered "cannot be verified" when an answer
existed. Five of them are outdated steps that it did not flag.

These scores cover the search and the verdict, not the reading of the tutorial. That has its own
score: how many of the annotated steps the agent finds by itself in a whole tutorial.

```
uv run stalesteps-eval evals/cases-extraction.json --extraction
```

On 17 tutorials, it finds 30 of 36 (23 December). It checks at most 15 steps per tutorial.

## What the traces changed

Two traces in Future AGI, both of the Redux chapter above, showed mistakes that the scores could
not see.

1. **The agent listed only install commands.** Its claims, such as "the package must be installed",
   are always true, so it flagged nothing. It now reads the code too: it finds 30 of 36 annotated
   steps instead of 18, and claims that are always true went from 24 to 0. Part of the gain comes
   from checking 15 steps per tutorial instead of 10.
2. **The agent said that `createStore` and `connect` still work.** Its proof was that the packages
   export them, but their types call both deprecated. Code now looks for official warnings before a
   step can be called fine.

Alerts on that chapter went from 0, to 1 after the first fix, to 4 after the second.

The first trace, with its 6 checked steps and no alert:

![Future AGI trace of the first review: the agent asks the model, reads sources and checks quotes](docs/first-trace.png)

## How it was built

The code was written with an AI coding assistant, Claude Code.
