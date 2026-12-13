import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../services/api'
import type { Order } from '../types/api'
import OrderCard from '../components/OrderCard'

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let controller: AbortController | null = null
    async function load() {
      controller?.abort(); const current = new AbortController(); controller = current
      try { const result = await api.getOrders(current.signal); if (!current.signal.aborted) { setOrders(result.orders); setError('') } }
      catch (cause) { if (!current.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load your orders.') }
    }
    void load(); const timer = window.setInterval(() => { if (!document.hidden) void load() }, 5_000)
    return () => { controller?.abort(); window.clearInterval(timer) }
  }, [attempt])
  return <section className="orders-page">
    <div className="dashboard-section-heading"><h1>My orders</h1><button className="subtle-button" onClick={() => setAttempt(value => value + 1)}>Refresh</button></div>
    <p>Your orders are saved privately in this browser for 30 days. Use this browser to show your collection code.</p>
    {error && <p role="alert" className="inline-error">{error}</p>}
    {!orders && !error && <p role="status">Loading your orders…</p>}
    {orders?.length === 0 && <div className="order-card"><p>No orders yet.</p><Link to="/" className="primary-button">Browse offers</Link></div>}
    <div className="orders-list">{orders?.map(order => <article className="order-card" key={order.id}>
      <OrderCard order={order} /><Link to={`/orders/${order.id}`} className="subtle-button">{order.status === 'pending_payment' ? 'Payment options' : 'View order'}</Link>
    </article>)}</div>
  </section>
}
