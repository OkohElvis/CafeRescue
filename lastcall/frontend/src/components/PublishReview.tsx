import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { api } from '../services/api'
import type { FoodDetection, ListingInput, ListingsResponse, Photo } from '../types/api'
import Icon from './Icon'

export interface DraftItem {
  key: number; name: string; description: string; category: string; quantity: string; price: string
  quantityEstimate?: number | null
}
export const emptyItem = (key: number): DraftItem => ({ key, name: '', description: '', category: 'Other', quantity: '1', price: '' })

export function detectionDrafts(items: FoodDetection[]): DraftItem[] {
  return items.map((item, key) => ({ key, name: item.name, description: item.description, category: item.category, quantity: item.quantity_estimate === null ? '' : String(item.quantity_estimate), quantityEstimate: item.quantity_estimate, price: '' }))
}

export function priceInCents(value: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null
  const [whole, decimal = ''] = value.split('.')
  const cents = Number(whole) * 100 + Number(decimal.padEnd(2, '0'))
  return Number.isSafeInteger(cents) && cents <= 1000000 ? cents : null
}

export function confirmedItems(items: DraftItem[]): ListingInput[] {
  if (items.length === 0 || items.length > 100) throw new Error('Add between 1 and 100 food products before publishing.')
  return items.map((item) => {
    const cents = priceInCents(item.price)
    const quantity = Number(item.quantity)
    if (!item.name.trim() || !item.category.trim() || !/^\d+$/.test(item.quantity) || quantity < 1 || quantity > 10000 || cents === null) {
      throw new Error('Give every item a name, category, a whole quantity from 1 to 10,000, and a euro price with up to two decimal places.')
    }
    return { name: item.name.trim(), description: item.description.trim(), category: item.category.trim(), quantity_available: quantity, price_cents: cents, currency: 'eur' }
  })
}

export function ReviewItems({ items, update, remove }: { items: DraftItem[]; update: (key: number, field: 'name' | 'description' | 'category' | 'quantity' | 'price', value: string) => void; remove: (key: number) => void }) {
  return <>{items.map((item, index) => (
    <div key={item.key} className="review-item">
      <div className="review-item-heading"><h3>Item {index + 1}</h3><button type="button" className="subtle-button" aria-label={`Remove item ${index + 1}`} onClick={() => remove(item.key)}><Icon name="close" /> Remove</button></div>
      <label>Food name<input required maxLength={200} value={item.name} onChange={(event) => update(item.key, 'name', event.target.value)} placeholder="e.g. Butter croissant" /></label>
      <label>Description <span>(optional)</span><textarea maxLength={2000} rows={2} value={item.description} onChange={(event) => update(item.key, 'description', event.target.value)} placeholder="Useful details for students" /></label>
      <label>Category<input required maxLength={80} value={item.category} onChange={(event) => update(item.key, 'category', event.target.value)} placeholder="e.g. Pastries" /></label>
      <div className="review-numbers"><label>Quantity {item.quantityEstimate !== undefined && <span>· verify estimate</span>}<input type="number" min="1" max="10000" step="1" required value={item.quantity} onChange={(event) => update(item.key, 'quantity', event.target.value)} placeholder="Enter actual quantity" /></label><label>Price per item (€)<input type="text" inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" maxLength={8} required value={item.price} onChange={(event) => update(item.key, 'price', event.target.value)} placeholder="1.50" /></label></div>
      {item.quantityEstimate === null && !item.quantity && <p className="section-description">AI couldn’t reliably count this product. Enter the actual quantity.</p>}
    </div>
  ))}</>
}

type ClassificationState = 'loading' | 'success' | 'error' | 'manual'

export default function PublishReview({ photo, onBusyChange, onReset }: { photo: Photo; onBusyChange: (busy: boolean) => void; onReset: () => void }) {
  const [items, setItems] = useState<DraftItem[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [published, setPublished] = useState<ListingsResponse | null>(null)
  const [classificationState, setClassificationState] = useState<ClassificationState>('loading')
  const [classificationError, setClassificationError] = useState<string | null>(null)
  const [detectedCount, setDetectedCount] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [edited, setEdited] = useState(false)
  const nextKey = useRef(0)
  const classificationVersion = useRef(0)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])

  useEffect(() => {
    const version = ++classificationVersion.current
    setClassificationState('loading')
    setClassificationError(null)
    setItems([])
    api.classifyPhoto(photo.id).then((result) => {
      if (classificationVersion.current !== version) return
      setItems(detectionDrafts(result.items))
      nextKey.current = result.items.length
      setDetectedCount(result.items.length)
      setClassificationState('success')
    }, (cause: unknown) => {
      if (classificationVersion.current !== version) return
      setClassificationError(cause instanceof Error ? cause.message : 'Classification failed. You can add food manually.')
      setClassificationState('error')
      setItems([emptyItem(0)])
      nextKey.current = 1
    })
    // Do not cancel an already-paid request on remount. Ignore late results,
    // including after staff choose manual entry, so edits are never overwritten.
    return () => { ++classificationVersion.current }
  }, [photo.id, attempt])

  function useManualEntry() {
    ++classificationVersion.current
    setClassificationState('manual')
    setItems([emptyItem(0)])
    nextKey.current = 1
  }

  function update(key: number, field: 'name' | 'description' | 'category' | 'quantity' | 'price', value: string) {
    setEdited(true)
    setItems((current) => current.map((item) => item.key === key ? { ...item, [field]: value } : item))
  }

  async function publish(event: FormEvent) {
    event.preventDefault()
    if (controller.current || published || classificationState === 'loading') return
    let payload: ListingInput[]
    try { payload = confirmedItems(items) } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Check every item before publishing.')
      return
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
      <div className="capture-actions"><Link to="/staff" className="primary-button">Back to dashboard <Icon name="arrow" /></Link><Link to="/staff#current-offers" className="subtle-button">Manage offers</Link><button type="button" className="subtle-button" onClick={onReset}>Add another photo</button></div>
    </section>
  )

  const loading = classificationState === 'loading'
  return (
    <form className="review-form" onSubmit={publish}>
      <div className="dashboard-section-heading"><div><span className="section-kicker">STEP 2 · REVIEW & PUBLISH</span><h2>{classificationState === 'success' ? `Detected ${detectedCount} food ${detectedCount === 1 ? 'product' : 'products'}` : 'What’s in the photo?'}</h2></div><Icon name="bag" /></div>
      {loading ? <div className="classification-notice"><p role="status" className="section-description">Checking the entire photo for food products…</p><button type="button" className="subtle-button" onClick={useManualEntry}>Add food manually instead</button></div> : <p className="section-description">Review every food type, correct each quantity, and set its discounted price. AI suggestions may miss or misidentify items.</p>}
      {classificationState === 'success' && detectedCount === 0 && <p role="status" className="classification-notice">No identifiable food was found. Add products manually below, or choose another photo.</p>}
      {classificationState === 'error' && <div className="inline-error" role="alert">{classificationError} {!edited && <button type="button" className="subtle-button" disabled={busy} onClick={() => setAttempt((value) => value + 1)}>Retry AI classification</button>}</div>}
      <fieldset disabled={busy || loading}>
        <ReviewItems items={items} update={update} remove={(key) => { setEdited(true); setItems((current) => current.filter((row) => row.key !== key)) }} />
        {!loading && items.length === 0 && <p className="publish-help">No items selected. Add a food product to continue.</p>}
        <button type="button" className="add-item-button" disabled={items.length >= 100} onClick={() => { const item = emptyItem(nextKey.current++); setEdited(true); setItems((current) => [...current, item]) }}><Icon name="plus" /> Add another food type</button>
        <p className="publish-help">Publishing makes all reviewed offers visible to students immediately. Nothing is published until you confirm.</p>
        <button type="submit" className="primary-button publish-button" disabled={items.length === 0}>{busy ? 'Publishing…' : `Publish ${items.length} ${items.length === 1 ? 'offer' : 'offers'}`} <Icon name="arrow" /></button>
      </fieldset>
      {busy && <p role="status" className="section-description">Saving your offers…</p>}
      {error && <p role="alert" className="inline-error">{error}</p>}
    </form>
  )
}
