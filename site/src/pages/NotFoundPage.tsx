import { useEffect } from 'react'
import { Link } from 'react-router'

export function NotFoundPage() {
  useEffect(() => {
    document.title = 'Not found · CNC Patterns'
  }, [])

  return (
    <section className="wrap section">
      <h1>That page isn't here</h1>
      <p>
        It may have moved. <Link to="/">See all patterns</Link>.
      </p>
    </section>
  )
}
