import { useEffect, useState } from 'react'
import { api } from '../services/api'
import type { Order } from '../types/api'
import OrderCard from './OrderCard'

function CollectionForm({ order, onCollected }: { order: Order; onCollected: (order: Order) => void }) {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return <form className="order-form" onSubmit={async event => {
    event.preventDefault(); setBusy(true); setError('')
    try { onCollected(await api.collectOrder(order.id, code)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not verify the collection.') }
    finally { setBusy(false) }
  }}>
    <label>Student’s collection code<input value={code} onChange={event => setCode(event.target.value)} required maxLength={32} autoComplete="off" autoCapitalize="characters" spellCheck={false} /></label>
    {error && <p role="alert" className="inline-error">{error}</p>}
    <button className="primary-button" disabled={busy}>{busy ? 'Verifying…' : 'Verify & mark collected'}</button>
  </form>
}

export default function StaffOrders() {
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let controller: AbortController | null = null
    async function load() {
      controller?.abort(); const current = new AbortController(); controller = current
      try { const result = await api.getStaffOrders(current.signal); if (!current.signal.aborted) { setOrders(result.orders); setError('') } }
      catch (cause) { if (!current.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load collections.') }
    }
    void load(); const timer = window.setInterval(() => { if (!document.hidden) void load() }, 10_000)
    return () => { controller?.abort(); window.clearInterval(timer) }
  }, [attempt])
  return <section aria-labelledby="collections-title">
    <div className="dashboard-section-heading"><h2 id="collections-title">Click & collect orders</h2><button className="subtle-button" onClick={() => setAttempt(value => value + 1)}>Refresh</button></div>
    {error && <p role="alert" className="inline-error">{error}</p>}
    {!orders && !error && <p role="status">Loading collections…</p>}
    {orders?.length === 0 && <p className="dashboard-panel">Paid orders will appear here. Refreshes every 10 seconds.</p>}
    <div className="orders-list">{orders?.map(order => <article className="order-card" key={order.id}>
      <OrderCard order={order} />
      {order.status === 'ready_for_collection' && <CollectionForm order={order} onCollected={() => setAttempt(value => value + 1)} />}
    </article>)}</div>
  </section>
}
