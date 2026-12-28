import type { Step } from './api'

const NAMES: Record<string, string> = {
  read: 'Tutorial read',
  resume: 'Resumed after a stop',
  extract: 'Steps found',
  limit: 'Limit reached',
  plan: 'Where to look',
  search: 'Source read',
  verdict: 'Verdict',
  error: 'Problem',
}

export function Steps({ steps, open }: { steps: Step[]; open: boolean }) {
  return (
    <details open={open}>
      <summary>What the agent did</summary>
      <ol className="steps">
        {steps.map((step, position) => (
          <li key={position}>
            <strong>{NAMES[step.name] ?? step.name}</strong> {describe(step)}{' '}
            {step.about && <code>{step.about}</code>}
          </li>
        ))}
      </ol>
    </details>
  )
}

function describe({ name, detail }: Step): string {
  if (name === 'verdict') return detail.replace('_', ' ')
  if (name !== 'plan') return detail
  const { origin, project, files, terms } = JSON.parse(detail)
  return `${project} on ${origin}, in ${files.join(', ')}, for ${terms.join(', ')}`
}
