import { useEffect, useState } from 'react'
import { api, messageOf, type Opinion } from './api'

/** A note for the author, written by the server from the confirmed steps. */
export function Corrections({ id, opinions }: { id: string; opinions: Record<number, Opinion> }) {
  const [markdown, setMarkdown] = useState<string | null>(null)
  const [error, setError] = useState<string>()

  useEffect(() => {
    let outdated = false
    api
      .corrections(id)
      .then((corrections) => {
        if (outdated) return
        setMarkdown(corrections.markdown)
        setError(undefined)
      })
      .catch((error) => {
        if (!outdated) setError(messageOf(error))
      })
    return () => {
      outdated = true
    }
  }, [id, opinions])

  if (error) return <p className="error">{error}</p>
  if (!markdown) return null
  const file = `data:text/markdown;charset=utf-8,${encodeURIComponent(markdown)}`
  return (
    <section>
      <h2>Note for the author</h2>
      <pre>{markdown}</pre>
      <a href={file} download="outdated-steps.md">
        Download the note
      </a>
    </section>
  )
}
