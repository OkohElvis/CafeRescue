import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { api } from '../services/api'
import type { Order } from '../types/api'
import OrderCard from '../components/OrderCard'

export default function OrderPage() {
  const { id = '' } = useParams()
  const [query] = useSearchParams()
  const [order, setOrder] = useState<Order | null>(null)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let controller: AbortController | null = null
    async function load() {
      controller?.abort(); const current = new AbortController(); controller = current
      try { const result = await api.getOrder(id, current.signal); if (!current.signal.aborted) { setOrder(result); setError('') } }
      catch (cause) { if (!current.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load this order.') }
    }
    void load(); const timer = window.setInterval(() => { if (!document.hidden) void load() }, 3_000)
    return () => { controller?.abort(); window.clearInterval(timer) }
  }, [id, attempt])
  async function action(cancel: boolean) {
    setBusy(true); setActionError('')
    try {
      if (cancel) { await api.cancelOrder(id); setAttempt(value => value + 1) }
      else {
        const result = await api.retryCheckout(id)
        if (result.checkout_url) window.location.assign(result.checkout_url)
        else setAttempt(value => value + 1)
      }
    } catch (cause) { setActionError(cause instanceof Error ? cause.message : 'Could not update this order.') }
    finally { setBusy(false) }
  }
  return <section className="orders-page">
    <h1>{order?.status === 'ready_for_collection' ? 'Order confirmed' : order?.status === 'collected' ? 'Order collected' : 'Your order'}</h1>
    {error && <p role="alert" className="inline-error">{error}<button className="subtle-button" onClick={() => setAttempt(value => value + 1)}>Refresh</button></p>}
    {!order && !error && <p role="status">Loading order…</p>}
    {order && <article className="order-card">
      <OrderCard order={order} />
      {order.status === 'pending_payment' && <>
        {query.has('cancelled') && <p>You returned from Checkout. You can resume payment or cancel your reservation below.</p>}
        <p>Reserved until {new Date(order.reservation_expires_at).toLocaleTimeString('en-IE', { hour: '2-digit', minute: '2-digit' })}. Unpaid reservations are released after expiry.</p>
        <div className="order-actions"><button className="primary-button" disabled={busy} onClick={() => void action(false)}>{busy ? 'Please wait…' : 'Continue to payment'}</button><button className="secondary-button" disabled={busy} onClick={() => void action(true)}>Cancel reservation</button></div>
      </>}
      {actionError && <p role="alert" className="inline-error">{actionError}</p>}
    </article>}
    <div className="order-actions"><Link to="/orders" className="subtle-button">My orders</Link><Link to="/" className="subtle-button">Browse offers</Link></div>
  </section>
}
