import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../services/api'
import type { Listing } from '../types/api'
import { demoPhoto, formatPrice, isDemoListing, listingName } from '../utils/listings'
import Icon from './Icon'

export default function StockRow({ listing, onUpdated }: { listing: Listing; onUpdated: (listing: Listing) => void }) {
  const [edit, setEdit] = useState<{ quantity: string; expected: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)
  const photo = listing.photo_id ? api.getPhotoUrl(listing.photo_id) : demoPhoto(listing)
  useEffect(() => () => controller.current?.abort(), [])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!edit || controller.current) return
    const quantity = Number(edit.quantity)
    if (!/^\d+$/.test(edit.quantity) || !Number.isInteger(quantity) || quantity > 10000) {
      setError('Enter a whole quantity between 0 and 10,000.')
      return
    }
    const request = new AbortController()
    controller.current = request
    setBusy(true)
    setError(null)
    try {
      const response = await api.updateStock(listing.id, quantity, edit.expected, request.signal)
      if (!request.signal.aborted) {
        onUpdated(response.listing)
        setEdit(null)
      }
    } catch (cause) {
      if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not update stock.')
    } finally {
      controller.current = null
      if (!request.signal.aborted) setBusy(false)
    }
  }

  return (
    <li className="stock-row">
      <div className="stock-row-summary">
        <div className="stock-thumbnail">{photo ? <img src={photo} alt="" loading="lazy" /> : <Icon name="bag" />}</div>
        <div className="stock-copy">
          <h3>{listingName(listing)}</h3>
          <p>{formatPrice(listing)} each {isDemoListing(listing) && <span>· Demo</span>}</p>
          <span className={`stock-status ${listing.quantity_available === 0 ? 'stock-empty' : ''}`}><span className="status-dot" />{listing.quantity_available > 0 ? `${listing.quantity_available} available` : 'Sold out'}</span>
        </div>
        {!edit && <button type="button" className="subtle-button" aria-label={`Update stock for ${listingName(listing)}`} onClick={() => { setError(null); setEdit({ quantity: String(listing.quantity_available), expected: listing.quantity_available }) }}>Update stock</button>}
      </div>
      {edit && (
        <form className="stock-editor" onSubmit={save}>
          <label>Quantity available<input type="number" min="0" max="10000" step="1" required value={edit.quantity} onChange={(event) => setEdit({ ...edit, quantity: event.target.value })} disabled={busy} autoFocus /></label>
          <button type="submit" className="primary-button" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
          <button type="button" className="subtle-button" disabled={busy} onClick={() => { setEdit(null); setError(null) }}>Cancel</button>
          <p>Use 0 when no portions remain. This updates availability on the student app.</p>
        </form>
      )}
      {error && <p className="inline-error" role="alert">{error}</p>}
    </li>
  )
}
