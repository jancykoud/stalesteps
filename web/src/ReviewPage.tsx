import { useEffect, useState } from 'react'
import { api, messageOf, type Opinion, type Review, type Verdict } from './api'
import { Corrections } from './Corrections'
import { FindingCard } from './FindingCard'
import { Steps } from './Steps'

const POLL_MS = 1000

export function ReviewPage({ id }: { id: string }) {
  const [review, setReview] = useState<Review>()
  const [error, setError] = useState<string>()

  useEffect(() => {
    let timer: number | undefined
    let left = false
    async function load() {
      try {
        const review = await api.review(id)
        if (left) return
        setReview(review)
        setError(undefined)
        if (review.status === 'running') timer = window.setTimeout(load, POLL_MS)
      } catch (error) {
        if (!left) setError(messageOf(error))
      }
    }
    load()
    return () => {
      left = true
      window.clearTimeout(timer)
    }
  }, [id])

  async function giveOpinion(position: number, opinion: Opinion | null) {
    try {
      setReview(await api.giveOpinion(id, position, opinion))
      setError(undefined)
    } catch (error) {
      setError(messageOf(error))
    }
  }

  const alert = error && (
    <p className="error" role="alert">
      {error}
    </p>
  )
  if (!review) return alert || <p>Loading</p>

  const { report } = review
  return (
    <>
      <h1>{review.title}</h1>
      {report?.tutorial.url && (
        <a href={report.tutorial.url} target="_blank" rel="noreferrer">
          {report.tutorial.url}
        </a>
      )}
      {alert}
      {review.status === 'running' && <p role="status">Checking the steps.</p>}
      {review.status === 'failed' && (
        <p className="error" role="alert">
          {review.error}
        </p>
      )}
      {report && (
        <>
          <p className="lead">{summarise(report)}</p>
          {report.findings.map((finding, position) => (
            <FindingCard
              key={position}
              finding={finding}
              publishedOn={report.tutorial.published_on}
              opinion={review.opinions[position]}
              onOpinion={(opinion) => giveOpinion(position, opinion)}
            />
          ))}
          <Corrections id={id} opinions={review.opinions} />
          <details>
            <summary>Tutorial text</summary>
            <pre>{report.tutorial.text}</pre>
          </details>
        </>
      )}
      <Steps steps={review.steps} open={review.status !== 'done'} />
    </>
  )
}

function summarise({ findings, invented }: NonNullable<Review['report']>): string {
  if (findings.length === 0) return 'This tutorial has no step that StaleSteps can check.'
  const count = (verdict: Verdict) =>
    findings.filter((finding) => finding.verdict === verdict).length
  return (
    `Steps checked: ${findings.length}. No longer work: ${count('broken')}. ` +
    `Discouraged: ${count('discouraged')}. Could not be verified: ${count('unverifiable')}.` +
    (invented.length > 0
      ? ` Dropped because the tutorial does not contain them: ${invented.length}.`
      : '')
  )
}
