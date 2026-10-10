import type { Order } from '../types/api'

export const orderStatus: Record<Order['status'], string> = {
  pending_payment: 'Confirming payment…', ready_for_collection: 'Ready for collection', collected: 'Collected',
  cancelled: 'Cancelled', expired: 'Expired', payment_failed: 'Payment failed',
}

export function euros(cents: number): string {
  return new Intl.NumberFormat('en-IE', { style: 'currency', currency: 'EUR' }).format(cents / 100)
}

export default function OrderCard({ order }: { order: Order }) {
  const paid = order.status === 'ready_for_collection' || order.status === 'collected'
  return <div className="order-details">
    <div className="order-heading"><h2>{order.product_name}</h2><span className={`activity-tag order-status-${order.status}`}>{orderStatus[order.status]}</span></div>
    <p className="order-number">Order #{order.id}</p>
    <p>{order.quantity} {order.quantity === 1 ? 'item' : 'items'} · {paid ? 'Total paid' : 'Total'} <strong>{euros(order.total_price_cents)}</strong></p>
    <p><strong>{order.cafe_name}</strong><br />{order.collection_location}</p>
    {paid && order.collection_code && <div className="collection-code"><span>Collection code</span><strong>{order.collection_code}</strong></div>}
    {order.status === 'pending_payment' && <p role="status">Waiting for verified payment. If you already paid, this page will update automatically. Your collection code will appear after confirmation.</p>}
    {order.collected_at && <p>Collected {new Date(order.collected_at).toLocaleString('en-IE')}</p>}
  </div>
}
