import { Layout } from './components/Layout'
import { useRoute } from './lib/router'
import { Home } from './pages/Home'
import { Results } from './pages/Results'
import { TestRunner } from './pages/TestRunner'

export default function App() {
  const route = useRoute()
  switch (route.name) {
    case 'test':
      return <TestRunner key={route.id} testId={route.id} />
    case 'results':
      return <Results key={route.id} testId={route.id} index={route.index} />
    default:
      return (
        <Layout>
          <Home />
        </Layout>
      )
  }
}
