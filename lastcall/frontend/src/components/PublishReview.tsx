import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { api } from '../services/api'
import type { FoodDetection, ItemPriceSuggestion, ListingInput, ListingsResponse, Photo, PriceSuggestions } from '../types/api'
import Icon from './Icon'

export interface DraftItem {
  key: number; name: string; description: string; category: string; quantity: string; price: string
  quantityEstimate?: number | null
  priceEdited?: boolean
  identityEdited?: boolean
  researchedPrice?: ItemPriceSuggestion
  researchedAt?: string
}
export const emptyItem = (key: number): DraftItem => ({ key, name: '', description: '', category: 'Other', quantity: '1', price: '' })

export function detectionDrafts(items: FoodDetection[]): DraftItem[] {
  return items.map((item, key) => ({ key, name: item.name, description: item.description, category: item.category, quantity: item.quantity_estimate === null ? '' : String(item.quantity_estimate), quantityEstimate: item.quantity_estimate, price: '' }))
}

export function applyPriceSuggestions(items: DraftItem[], prices: PriceSuggestions): DraftItem[] {
  const byIndex = new Map(prices.items.map(price => [price.item_index, price]))
  return items.map(item => {
    const suggestion = byIndex.get(item.key)
    // Keys remain stable when detections are removed or manual rows are added.
    // Never replace a staff-entered (or deliberately cleared) price, or apply
    // research to a product whose identity staff have corrected.
    if (!suggestion || item.identityEdited || item.name !== suggestion.name) return item
    return { ...item, researchedPrice: suggestion, researchedAt: prices.researched_at,
      price: !item.priceEdited && item.price === '' && suggestion.average_price_cents !== null
        ? (suggestion.average_price_cents / 100).toFixed(2) : item.price,
    }
  })
}

export function editDraft(item: DraftItem, field: 'name' | 'description' | 'category' | 'quantity' | 'price', value: string): DraftItem {
  if (field === 'price') return { ...item, price: value, priceEdited: true }
  if (field === 'name' || field === 'description' || field === 'category') {
    return { ...item, [field]: value, identityEdited: true, researchedPrice: undefined,
      price: item.researchedPrice && !item.priceEdited ? '' : item.price,
    }
  }
  return { ...item, [field]: value }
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
      {item.researchedPrice && <div className="price-research">
        <p>{item.researchedPrice.average_price_cents !== null && <strong>Dublin sample average: €{(item.researchedPrice.average_price_cents / 100).toFixed(2)} per item. </strong>}{item.researchedPrice.note}</p>
        {item.researchedAt && <p>Researched {new Date(item.researchedAt).toLocaleString('en-IE')} · AI matched these menus; check the product and portion.</p>}
        {item.researchedPrice.samples.length > 0 && <details><summary>Menu sources ({item.researchedPrice.samples.length})</summary><ul>{item.researchedPrice.samples.map(sample => <li key={sample.url}><a href={sample.url} target="_blank" rel="noopener noreferrer">{sample.cafe_name} · {sample.product_name} · €{(sample.price_cents / 100).toFixed(2)}</a><p>{sample.evidence_quote}</p></li>)}</ul></details>}
      </div>}
    </div>
  ))}</>
}

type ClassificationState = 'loading' | 'success' | 'error' | 'manual'

export default function PublishReview({ photo, onBusyChange, onReset, manual = false, resetLabel = 'Add another photo' }: { photo: Photo; onBusyChange: (busy: boolean) => void; onReset: () => void; manual?: boolean; resetLabel?: string }) {
  const [items, setItems] = useState<DraftItem[]>(manual ? [emptyItem(0)] : [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [published, setPublished] = useState<ListingsResponse | null>(null)
  const [classificationState, setClassificationState] = useState<ClassificationState>(manual ? 'manual' : 'loading')
  const [classificationError, setClassificationError] = useState<string | null>(null)
  const [detectedCount, setDetectedCount] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [edited, setEdited] = useState(false)
  const [pricingState, setPricingState] = useState<'idle' | 'loading' | 'success' | 'error'>('idle')
  const [pricingError, setPricingError] = useState<string | null>(null)
  const nextKey = useRef(manual ? 1 : 0)
  const classificationVersion = useRef(0)
  const pricingVersion = useRef(0)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])

  function loadPrices() {
    const version = ++pricingVersion.current
    setPricingState('loading')
    setPricingError(null)
    api.researchPrices(photo.id).then(result => {
      if (version !== pricingVersion.current) return
      setItems(current => applyPriceSuggestions(current, result))
      setPricingState('success')
    }, (cause: unknown) => {
      if (version !== pricingVersion.current) return
      setPricingError(cause instanceof Error ? cause.message : 'Price research failed. Enter prices manually.')
      setPricingState('error')
    })
  }

  useEffect(() => {
    if (manual) return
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
      if (result.items.length) loadPrices()
    }, (cause: unknown) => {
      if (classificationVersion.current !== version) return
      setClassificationError(cause instanceof Error ? cause.message : 'Classification failed. You can add food manually.')
      setClassificationState('error')
      setItems([emptyItem(0)])
      nextKey.current = 1
    })
    // Do not cancel an already-paid request on remount. Ignore late results,
    // including after staff choose manual entry, so edits are never overwritten.
    return () => { ++classificationVersion.current; ++pricingVersion.current }
  }, [photo.id, attempt, manual])

  function useManualEntry() {
    ++classificationVersion.current
    ++pricingVersion.current
    setPricingState('idle')
    setClassificationState('manual')
    setItems([emptyItem(0)])
    nextKey.current = 1
  }

  function update(key: number, field: 'name' | 'description' | 'category' | 'quantity' | 'price', value: string) {
    setEdited(true)
    setItems((current) => current.map((item) => item.key === key ? editDraft(item, field, value) : item))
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
    ++pricingVersion.current // Freeze the confirmed prices before sending them.
    setPricingState('idle')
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
      <div className="capture-actions"><Link to="/staff" className="primary-button">Back to dashboard <Icon name="arrow" /></Link><Link to="/staff#current-offers" className="subtle-button">Manage offers</Link><button type="button" className="subtle-button" onClick={onReset}>{resetLabel}</button></div>
    </section>
  )

  const loading = classificationState === 'loading'
  return (
    <form className="review-form" onSubmit={publish}>
      <div className="dashboard-section-heading"><div><span className="section-kicker">STEP 2 · REVIEW & PUBLISH</span><h2>{classificationState === 'success' ? `Detected ${detectedCount} food ${detectedCount === 1 ? 'product' : 'products'}` : 'What’s in the photo?'}</h2></div><Icon name="bag" /></div>
      {loading ? <div className="classification-notice"><p role="status" className="section-description">Checking the entire photo for food products…</p><button type="button" className="subtle-button" onClick={useManualEntry}>Add food manually instead</button></div> : <p className="section-description">Review every food type and quantity. Dublin menu averages fill available prices; adjust them for your surplus offers. AI suggestions may miss or misidentify items.</p>}
      {pricingState === 'loading' && <p role="status" className="classification-notice">Researching comparable Dublin café menu prices… You can keep editing; your changes will be preserved.</p>}
      {pricingState === 'error' && <div className="inline-error" role="alert">{pricingError} <button type="button" className="subtle-button" disabled={busy} onClick={loadPrices}>Retry price research</button></div>}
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
