import type { Finding, Opinion, Verdict } from './api'

const VERDICTS: Record<Verdict, string> = {
  works: 'Still works',
  discouraged: 'Works, but discouraged',
  broken: 'No longer works',
  unverifiable: 'Cannot be verified',
}

interface Props {
  finding: Finding
  publishedOn: string | null
  opinion: Opinion | undefined
  onOpinion: (opinion: Opinion | null) => void
}

export function FindingCard({ finding, publishedOn, opinion, onOpinion }: Props) {
  const { evidence } = finding
  const outdated = finding.verdict === 'broken' || finding.verdict === 'discouraged'
  const button = (value: Opinion, label: string) => (
    <button
      aria-pressed={opinion === value}
      onClick={() => onOpinion(opinion === value ? null : value)}
    >
      {label}
    </button>
  )
  return (
    <article className={finding.verdict}>
      <p className="verdict">{VERDICTS[finding.verdict]}</p>
      <h2>{finding.rejected_because ?? finding.explanation}</h2>
      <div className="quotes">
        <figure>
          <figcaption>The tutorial says{publishedOn && `, ${publishedOn}`}</figcaption>
          <blockquote>{finding.instruction.quote}</blockquote>
        </figure>
        {evidence && (
          <figure>
            <figcaption>
              The project says, version {shorten(evidence.version)}
              {evidence.published_on && `, ${evidence.published_on}`}
            </figcaption>
            <blockquote>{finding.evidence_quote}</blockquote>
            <a href={evidence.url} target="_blank" rel="noreferrer">
              {evidence.location}
            </a>
          </figure>
        )}
      </div>
      {outdated && (
        <div className="actions">
          {button('confirmed', 'Confirm')}
          {button('dismissed', 'Dismiss')}
        </div>
      )}
    </article>
  )
}

/** Shortens a commit id the way GitHub does. Package versions stay as they are. */
function shorten(version: string): string {
  return /^[0-9a-f]{40}$/.test(version) ? version.slice(0, 7) : version
}
