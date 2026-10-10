import { Link, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import CapturePage from './pages/CapturePage'
import DashboardPage from './pages/DashboardPage'
import MarketplacePage from './pages/MarketplacePage'
import SubscriptionPage from './pages/SubscriptionPage'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<MarketplacePage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="capture" element={<CapturePage />} />
        <Route path="subscription" element={<SubscriptionPage />} />
        <Route
          path="*"
          element={
            <section>
              <h1 className="text-2xl font-bold">Page not found</h1>
              <Link to="/" className="mt-3 inline-block underline">
                Return to the marketplace
              </Link>
            </section>
          }
        />
      </Route>
    </Routes>
  )
}
