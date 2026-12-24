import { useSyncExternalStore } from 'react'
import { Home } from './Home'
import { ReviewPage } from './ReviewPage'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  const id = hash.match(/^#\/reviews\/(\w+)$/)?.[1]
  return (
    <>
      <header>
        <a href="#/">StaleSteps</a>
      </header>
      <main>{id ? <ReviewPage key={id} id={id} /> : <Home />}</main>
    </>
  )
}
