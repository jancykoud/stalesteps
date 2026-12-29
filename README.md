![StaleSteps: finds the outdated steps in a tutorial, and proves it](docs/banner.png)

# StaleSteps

**You follow a tutorial, step 4 fails, and you think it is your fault. Often the tutorial is simply
old:** the function it uses was removed, or the package was abandoned.

StaleSteps is an agent that reads a tutorial, checks its steps against what the projects ship today,
and shows the proof for every step it flags. It is for people who learn from tutorials, and for the
authors who keep them alive.

| | |
| --- | --- |
| **It proves what it says** | Every alert comes with its evidence: a quote that code found in the project's own files, or the list of exports that code read. |
| **It admits what it cannot settle** | Without enough evidence, the answer is "cannot be verified". |
| **It finishes the job** | Kill it in the middle of a review, start it again: it goes on from the last checked step. |
| **It is measured** | 17 of 20 right on the first run, on steps it had never seen, with no false alert. [All the scores, mistakes included](#score-it). |

![A flagged step: on the left what the tutorial says, on the right what the project says today, with its source](docs/verdict.png)

**Status:** early version. It checks JavaScript and TypeScript tutorials, using npm packages and
files in public GitHub repositories.

[Run it](#run-it) · [How it avoids making things up](#how-it-avoids-making-things-up) ·
[Future AGI traces](#see-what-the-agent-did) · [Scores](#score-it)

## Example

On 25 December 2026, it checked
[a chapter of a well-known React tutorial](https://github.com/verekia/js-stack-from-scratch/blob/68fdf20c078a6e97bcebfb2fa0bb70a13d2c9d30/tutorial/05-redux-immutable-fetch.md)
in 65 seconds. It read 11 steps and flagged 5:

| The tutorial says | The project says today |
| --- | --- |
| `import thunkMiddleware from 'redux-thunk'` | redux-thunk 3.1.0 has no default export (list read by code) |
| `import { createStore, combineReducers } from 'redux'` | "We recommend using the `configureStore` method" (types of redux) |
| `import { connect } from 'react-redux'` | "We recommend using the `useSelector` and `useDispatch` hooks instead" (types of react-redux) |
| `import { AppContainer } from 'react-hot-loader'` | "React-Hot-Loader is expected to be replaced by React Fast Refresh" (its README) |
| `import configureMockStore from 'redux-mock-store'` | "The Redux team does not recommend testing using this library" (its README) |

It could not settle one step, whether `isomorphic-fetch` is still maintained, and said so. It also
missed one: `fetchMock.restore()`, which no longer exists.

Two more tutorials, checked the same day:

- [React Router 5 quick start](https://github.com/remix-run/react-router/blob/v5.2.0/packages/react-router-dom/docs/guides/quick-start.md),
  8 seconds, 4 flagged: `Switch` and `useRouteMatch` no longer exist, and `create-react-app` and
  `react-router-dom` are being left behind.
- [How to GraphQL, React and Apollo](https://github.com/howtographql/howtographql/blob/master/content/frontend/react-apollo/1-getting-started.md),
  27 seconds, 4 flagged: `ApolloProvider` moved, `ReactDOM.render` was removed, and
  `createHttpLink` and `create-react-app` are deprecated.

## What it says about each step

- **Still works:** the project's own files confirm it.
- **Works, but discouraged:** the project calls it deprecated, legacy or unmaintained.
- **No longer works:** what the step needs was removed.
- **Cannot be verified:** the files do not settle it.

## How it avoids making things up

1. The model lists the steps. Code drops any step that is not quoted from the tutorial.
2. Code gathers the evidence, without the model: the npm entry of the package, official warnings
   (`@deprecated` comments, notices in the README), upgrade notes, and the lines that mention the
   function. When it can read the complete list of what the package exports, it compares the names
   that the step imports with that list.
3. The model gives a verdict with a quote. Code rejects the verdict when the quote is not in the
   evidence, when an alert quotes a sentence that does not say the step is outdated, or when an
   alert says that something is gone although the package still exports it.
4. If the evidence does not settle the step, the model may ask for one more source. Otherwise the
   answer is "cannot be verified".

Here, in a Future AGI trace, the model quoted a line that is not in the source. Code refused it, and
the agent had to try again:

![Trace of a refused quote: the output says that the quoted evidence is not in the source](docs/caught-quote.png)

The checks that code makes before the model answers cover npm packages only.

A verified quote proves the text exists. It does not prove the model read it correctly, so a
person must confirm each flagged step.

StaleSteps never runs the tutorial. It can miss a step that fails for another reason.

## It finishes what it started

[Omega](https://github.com/future-agi/omega), the open-source agent framework of Future AGI, runs
each review. It lists the steps, starts eight checks at a time, and saves a checkpoint on disk after
each check. The checks themselves are the Python functions described above.

Stop StaleSteps in the middle of a review, even with `kill -9`, then start it again:

- the page finds its review and finishes it, and "What the agent did" shows how many steps were
  already checked
- the command line finishes the review when you run the same command again

A finished check is not done twice. A check that was cut starts over.

![The list of what the agent did, with the line: Resumed after a stop, 4 of 11 steps were already checked](docs/resumed.png)

We killed a real review of the Redux chapter after 3 of its 11 steps. It finished with the same 5
alerts as a review without a stop. With a fake model, 24 reviews killed at random moments, up to 5
times each, all ended with every step checked, in the right order.

## Run it

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Node.js 22.18+, and a model endpoint that
speaks the OpenAI chat completions format. Set the first three variables listed in `.env.example`,
then:

```
uv sync
npm --prefix omega ci
uv run stalesteps https://example.org/some-tutorial
```

Eight steps are checked at the same time. If your plan limits the calls per minute, set
`STALESTEPS_LLM_CALLS_PER_MINUTE`, so that calls wait instead of being refused.

A Markdown file works too. Add `--json` for the full report, including each step of the agent.

### In a browser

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
uv run pytest            # no network, no key; runs the real Omega, and kills it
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
| `cases.json`, current version (25 December) | 29 of 33 | 0 |
| `unseen.json`, first run, on steps never used before (22 December) | **9 of 13** | 0 |
| `unseen.json`, current version (25 December) | 11 of 13 | 0 |
| `fresh.json`, first run, on steps never used before (24 December) | **17 of 20** | 0 |
| `fresh.json`, current version (25 December) | 18 of 20 | 0 |

The first runs, in bold, are the fair figures: the agent was changed after looking at the other
results. The expected answers of `fresh.json` were written before its first run, and the quotes
that prove them were added after it. Its 20 steps come from other tutorials. Only one of its packages had been used before. These sets are small: one
step is worth 3 to 8 points.

The current version makes 8 mistakes. Six are outdated steps that it did not flag, one is a step
that still works and that it could not confirm, and one is a wrong "still works": it says that
Travis CI is free for open source, which its source does not say.

These scores cover the search and the verdict, not the reading of the tutorial. That has its own
score: how many of the annotated steps the agent finds by itself in a whole tutorial.

```
uv run stalesteps-eval evals/cases-extraction.json --extraction
```

On 17 tutorials, it finds 31 of 36 (25 December). It checks at most 15 steps per tutorial.

## What the traces changed

Traces in Future AGI, all of the Redux chapter above, showed problems that the scores could not
see.

1. **The agent listed only install commands.** Its claims, such as "the package must be installed",
   are always true, so it flagged nothing. It now reads the code too: it finds 30 of 36 annotated
   steps instead of 18, and claims that are always true went from 24 to 0. Part of the gain comes
   from checking 15 steps per tutorial instead of 10.
2. **The agent said that `createStore` and `connect` still work.** Its proof was that the packages
   export them, but their types call both deprecated. Code now looks for official warnings before a
   step can be called fine.

3. **A review took 475 seconds.** The trace showed 40 model calls, one after the other, and 7 of them
   took more than half of the time. Code now gathers the evidence first, steps are checked in
   parallel, and a call that hangs is sent again sooner. The same chapter takes 65 seconds.

Alerts on that chapter went from 0, to 1 after the first fix, to 4 after the second. Comparing
imports with the real exports brought the fifth.

The first trace, with its 6 checked steps and no alert:

![Future AGI trace of the first review: the agent asks the model, reads sources and checks quotes](docs/first-trace.png)

## How it was built

The code was written with an AI coding assistant, Claude Code.
