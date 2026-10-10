import { Link, Navigate, Outlet, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import CapturePage from './pages/CapturePage'
import PiUploadsPage from './pages/PiUploadsPage'
import DashboardPage from './pages/DashboardPage'
import MarketplacePage from './pages/MarketplacePage'
import CollectionsPage from './pages/CollectionsPage'
import StaffGate from './components/StaffGate'
import OrdersPage from './pages/OrdersPage'
import OrderPage from './pages/OrderPage'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout audience="consumer" />}>
        <Route index element={<MarketplacePage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="orders/:id" element={<OrderPage />} />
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
      <Route path="staff" element={<Layout audience="staff" />}>
        <Route element={<StaffGate><Outlet /></StaffGate>}>
          <Route index element={<DashboardPage />} />
          <Route path="capture" element={<CapturePage />} />
          <Route path="capture/pi" element={<PiUploadsPage />} />
          <Route path="collections" element={<CollectionsPage />} />
          <Route path="*" element={<section><h1 className="text-2xl font-bold">Staff page not found</h1><Link to="/staff" className="mt-3 inline-block underline">Return to the café dashboard</Link></section>} />
        </Route>
      </Route>
      {/* Preserve old bookmarks without bringing the two menus together. */}
      <Route path="dashboard" element={<Navigate to="/staff" replace />} />
      <Route path="capture" element={<Navigate to="/staff/capture" replace />} />
      <Route path="subscription" element={<Navigate to="/staff" replace />} />
    </Routes>
  )
}
