// Runs one review as an Omega workflow, and saves a checkpoint each time a step is checked.
// When this process or its parent is killed, starting it again on the same file resumes the review.
//
// The three tools live in Python (src/stalesteps/omega.py). The two processes exchange one JSON
// object per line: calls and the final report leave on stdout, answers arrive on stdin.

import { readFileSync, renameSync, writeFileSync } from 'node:fs'
import { createInterface } from 'node:readline'
import {
  AgentWorkflowRunner,
  OmegaRuntime,
  ProviderRegistry,
  ToolRegistry,
  defineWorkflow,
  inputStep,
  mapStep,
  outputStep,
  tool,
  toolStep,
} from '@future-agi/omega-core'

// How many steps are checked at the same time.
const AT_ONCE = 8

const file = process.argv[2]
const saved = JSON.parse(readFileSync(file, 'utf8'))

const waiting = new Map()
let calls = 0

function send(message) {
  process.stdout.write(`${JSON.stringify(message)}\n`)
}

function askPython(name, input) {
  return new Promise((resolve, reject) => {
    calls += 1
    waiting.set(calls, { resolve, reject })
    send({ call: calls, tool: name, input })
  })
}

createInterface({ input: process.stdin })
  .on('line', (line) => {
    const { call, output, error } = JSON.parse(line)
    const { resolve, reject } = waiting.get(call)
    waiting.delete(call)
    if (error === undefined) resolve(output)
    else reject(new Error(error))
  })
  // The parent is gone. The file holds everything needed to go on later.
  .on('close', () => process.exit(1))

const tools = new ToolRegistry()
for (const [name, description, inputSchema] of [
  ['read', 'Read the tutorial.', { url: 'string', text: 'string' }],
  ['plan', 'List the steps of the tutorial that may have aged.', { tutorial: 'object' }],
  ['check', 'Check one step against what the project ships today.', { step: 'object' }],
]) {
  tools.register(
    tool({
      name,
      description,
      inputSchema,
      // Omega adds an id of its own, which changes at each run.
      execute: ({ callId, ...input }) => askPython(name, input),
    }),
  )
}

const checkOne = defineWorkflow({
  id: 'check-one-step',
  name: 'Check one step',
  steps: [
    inputStep(),
    toolStep('check', 'check', { arguments: { step: '{{input}}' } }),
    outputStep('finding', { inputFrom: 'nodes.check.content' }),
  ],
})

const { workflow } = defineWorkflow({
  id: 'review-tutorial',
  name: 'Review a tutorial',
  steps: [
    inputStep(),
    toolStep('read', 'read', { arguments: { url: '{{input.url}}', text: '{{input.text}}' } }),
    toolStep('plan', 'plan', { arguments: { tutorial: '{{nodes.read.content}}' } }),
    mapStep('checks', checkOne, { inputFrom: 'nodes.plan.content.checks', maxConcurrency: AT_ONCE }),
    outputStep('report', {
      input: {
        tutorial: '{{nodes.read.content}}',
        invented: '{{nodes.plan.content.invented}}',
        findings: '{{nodes.checks}}',
      },
    }),
  ],
})

/** Omega waits for this function, so a checkpoint is on disk before the work goes on. */
function save(event) {
  if (event.kind !== 'workflow.checkpointed') return
  // Renaming is atomic: a kill during the write leaves the previous checkpoint intact.
  writeFileSync(`${file}.tmp`, JSON.stringify({ ...saved, checkpoint: event.checkpoint }))
  renameSync(`${file}.tmp`, file)
}

const runner = new AgentWorkflowRunner({
  runtime: new OmegaRuntime({ tools, providers: new ProviderRegistry() }),
  agents: [],
  onEvent: save,
})

/** The kill can fall between the answer of a check and the end of its small workflow. */
function isDone({ status, checkpoint }) {
  return status === 'succeeded' || checkpoint?.state.nodes.check !== undefined
}

const { request, checkpoint } = saved
if (checkpoint) {
  const checks = checkpoint.state.inFlightChildRuns?.checks?.childRuns ?? []
  send({
    resumed: checks.filter(isDone).length,
    planned: checkpoint.state.nodes.plan?.content.checks.length ?? null,
  })
}
const run = checkpoint
  ? await runner.resume(workflow, { input: request }, { checkpoint })
  : await runner.run(workflow, { input: request })
send(run.status === 'succeeded' ? { report: run.output } : { failed: run.error ?? run.status })
// Leaves once the last line is written, although stdin is still open.
process.stdout.write('', () => process.exit(0))
