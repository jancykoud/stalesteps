import { type FormEvent, useEffect, useState } from 'react'
import { api, messageOf, type Settings, type Summary } from './api'

const STATUS = { running: 'Checking', done: 'Checked', failed: 'Failed' }

export function Home() {
  const [settings, setSettings] = useState<Settings>()
  const [reviews, setReviews] = useState<Summary[]>([])
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [pasting, setPasting] = useState(false)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string>()

  useEffect(() => {
    Promise.all([api.settings(), api.reviews()])
      .then(([settings, reviews]) => {
        setSettings(settings)
        setReviews(reviews)
      })
      .catch((error) => setError(messageOf(error)))
  }, [])

  async function start(event: FormEvent) {
    event.preventDefault()
    setStarting(true)
    setError(undefined)
    try {
      const review = await api.start(pasting ? { text } : { url })
      window.location.hash = `#/reviews/${review.id}`
    } catch (error) {
      setError(messageOf(error))
      setStarting(false)
    }
  }

  const filled = (pasting ? text : url).trim() !== ''
  return (
    <>
      <h1>Does this tutorial still work?</h1>
      <p className="lead">
        StaleSteps finds the steps that no longer work, and shows the proof from the projects themselves.
        It checks JavaScript and TypeScript tutorials.
      </p>
      {settings && !settings.ready && (
        <p className="notice" role="status">
          No review can start yet. {settings.problem}
        </p>
      )}
      <form onSubmit={start}>
        {pasting ? (
          <>
            <label htmlFor="text">Tutorial text</label>
            <textarea
              id="text"
              rows={14}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </>
        ) : (
          <>
            <label htmlFor="url">Tutorial address</label>
            <input
              id="url"
              type="url"
              placeholder="https://"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
          </>
        )}
        <div className="actions">
          <button className="primary" disabled={!settings?.ready || !filled || starting}>
            Check this tutorial
          </button>
          <button type="button" onClick={() => setPasting(!pasting)}>
            {pasting ? 'Use an address instead' : 'Paste the text instead'}
          </button>
        </div>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {reviews.length > 0 && (
        <section>
          <h2>Past reviews</h2>
          <ul className="history">
            {reviews.map((review) => (
              <li key={review.id}>
                <a href={`#/reviews/${review.id}`}>{review.title}</a>
                <span>
                  {STATUS[review.status]}, {new Date(review.created_at).toLocaleString('en-GB')}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
