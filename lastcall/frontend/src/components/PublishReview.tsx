import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { api } from '../services/api'
import type { ListingInput, ListingsResponse, Photo } from '../types/api'
import Icon from './Icon'

interface DraftItem { key: number; name: string; description: string; quantity: string; price: string }
const emptyItem = (key: number): DraftItem => ({ key, name: '', description: '', quantity: '1', price: '' })

export function priceInCents(value: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null
  const [whole, decimal = ''] = value.split('.')
  const cents = Number(whole) * 100 + Number(decimal.padEnd(2, '0'))
  return Number.isSafeInteger(cents) && cents <= 1000000 ? cents : null
}

export default function PublishReview({ photo, onBusyChange, onReset }: { photo: Photo; onBusyChange: (busy: boolean) => void; onReset: () => void }) {
  const [items, setItems] = useState<DraftItem[]>([emptyItem(0)])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [published, setPublished] = useState<ListingsResponse | null>(null)
  const nextKey = useRef(1)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])

  function update(key: number, field: keyof Omit<DraftItem, 'key'>, value: string) {
    setItems((current) => current.map((item) => item.key === key ? { ...item, [field]: value } : item))
  }

  async function publish(event: FormEvent) {
    event.preventDefault()
    if (controller.current || published) return
    const payload: ListingInput[] = []
    for (const item of items) {
      const cents = priceInCents(item.price)
      const quantity = Number(item.quantity)
      if (!item.name.trim() || !/^\d+$/.test(item.quantity) || quantity < 1 || quantity > 10000 || cents === null) {
        setError('Give every item a name, a whole quantity from 1 to 10,000, and a euro price with up to two decimal places.')
        return
      }
      payload.push({ name: item.name.trim(), description: item.description.trim(), quantity_available: quantity, price_cents: cents, currency: 'eur' })
    }
    const request = new AbortController()
    controller.current = request
    setBusy(true)
    onBusyChange(true)
    setError(null)
    try {
      const result = await api.publishListings({ photo_id: photo.id, items: payload }, request.signal)
      if (!request.signal.aborted) setPublished(result)
    } catch (cause) {
      if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not publish offers.')
    } finally {
      controller.current = null
      if (!request.signal.aborted) { setBusy(false); onBusyChange(false) }
    }
  }

  if (published) return (
    <section className="publish-success" aria-labelledby="publish-success-title">
      <span className="state-icon"><Icon name="check" /></span>
      <h2 id="publish-success-title" role="status">{published.total} {published.total === 1 ? 'offer is' : 'offers are'} live!</h2>
      <p>Your food photo and reviewed details are now on the student marketplace.</p>
      <div className="capture-actions"><Link to="/dashboard" className="primary-button">Back to dashboard <Icon name="arrow" /></Link><Link to="/" className="subtle-button">View marketplace</Link><button type="button" className="subtle-button" onClick={onReset}>Add another photo</button></div>
    </section>
  )

  return (
    <form className="review-form" onSubmit={publish}>
      <div className="dashboard-section-heading"><div><span className="section-kicker">STEP 2 · REVIEW & PUBLISH</span><h2>What’s in the photo?</h2></div><Icon name="bag" /></div>
      <p className="section-description">Enter each food type, check the quantity, and set its discounted price. Add several items from the same photo.</p>
      <fieldset disabled={busy}>
        {items.map((item, index) => (
          <div key={item.key} className="review-item">
            <div className="review-item-heading"><h3>Item {index + 1}</h3>{items.length > 1 && <button type="button" className="subtle-button" aria-label={`Remove item ${index + 1}`} onClick={() => setItems((current) => current.filter((row) => row.key !== item.key))}><Icon name="close" /> Remove</button>}</div>
            <label>Food name<input required maxLength={200} value={item.name} onChange={(event) => update(item.key, 'name', event.target.value)} placeholder="e.g. Butter croissant" /></label>
            <label>Description <span>(optional)</span><textarea maxLength={2000} rows={2} value={item.description} onChange={(event) => update(item.key, 'description', event.target.value)} placeholder="Useful details for students" /></label>
            <div className="review-numbers"><label>Quantity<input type="number" min="1" max="10000" step="1" required value={item.quantity} onChange={(event) => update(item.key, 'quantity', event.target.value)} /></label><label>Price per item (€)<input type="text" inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" maxLength={8} required value={item.price} onChange={(event) => update(item.key, 'price', event.target.value)} placeholder="1.50" /></label></div>
          </div>
        ))}
        <button type="button" className="add-item-button" disabled={items.length >= 30} onClick={() => { const item = emptyItem(nextKey.current++); setItems((current) => [...current, item]) }}><Icon name="plus" /> Add another food type</button>
        <p className="publish-help">Publishing makes these offers visible to students immediately. Review every detail before continuing.</p>
        <button type="submit" className="primary-button publish-button">{busy ? 'Publishing…' : `Publish ${items.length} ${items.length === 1 ? 'offer' : 'offers'}`} <Icon name="arrow" /></button>
      </fieldset>
      {busy && <p role="status" className="section-description">Saving your offers…</p>}
      {error && <p role="alert" className="inline-error">{error}</p>}
    </form>
  )
}
