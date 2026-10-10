import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { Listing } from '../types/api'
import { demoPhoto, formatPrice, isDemoListing, listingName } from '../utils/listings'
import Icon from './Icon'
import { api } from '../services/api'
import { euros } from './OrderCard'
import { checkoutRequestId } from '../utils/checkout'

export default function OfferDialog({ listing, onClose }: { listing: Listing; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const [quantity, setQuantity] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inFlight = useRef(false)
  const photo = listing.photo_id ? api.getPhotoUrl(listing.photo_id) : demoPhoto(listing)

  async function buy(event: React.FormEvent) {
    event.preventDefault()
    if (inFlight.current) return
    inFlight.current = true; setBusy(true); setError('')
    try {
      const storageKey = `lastcall-checkout:${listing.id}:${quantity}`
      const requestId = sessionStorage.getItem(storageKey) || checkoutRequestId()
      sessionStorage.setItem(storageKey, requestId)
      const result = await api.createCheckout(listing.id, quantity, requestId)
      sessionStorage.removeItem(storageKey)
      if (result.checkout_url) window.location.assign(result.checkout_url)
      else navigate(`/orders/${result.order_id}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start checkout.')
      setBusy(false); inFlight.current = false
    }
  }

  useEffect(() => {
    const dialog = dialogRef.current
    const overflow = document.body.style.overflow
    dialog?.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      dialog?.close()
      document.body.style.overflow = overflow
    }
  }, [])

  return (
    <dialog
      ref={dialogRef}
      className="offer-dialog"
      aria-labelledby="offer-dialog-title"
      aria-describedby="offer-dialog-description"
      onCancel={onClose}
      onClick={(event) => { if (event.target === event.currentTarget) onClose() }}
    >
      <div className="offer-dialog-inner">
        <button type="button" className="dialog-close" aria-label="Close offer" onClick={onClose} autoFocus><Icon name="close" /></button>
        {photo && <img className="dialog-photo" src={photo} alt={`${listing.photo_id ? 'Café photo for' : 'Illustrative photo of'} ${listingName(listing)}`} />}
        <span className="eyebrow"><Icon name="leaf" /> {isDemoListing(listing) ? 'Demo offer · illustrative photo' : 'A little rescue, a lovely find'}</span>
        <div className="dialog-heading"><h2 id="offer-dialog-title">{listingName(listing)}</h2><span className="offer-price">{formatPrice(listing)}</span></div>
        <p id="offer-dialog-description">{listing.description}</p>
        <div className="dialog-collection"><Icon name="pin" /><div><strong>{listing.cafe_name}</strong><span>{listing.collection_location}</span><span>{listing.quantity_available} available · Collection only</span></div></div>
        <p className="dialog-note">
          {isDemoListing(listing)
            ? 'This is a sample offer for the Café Rescue prototype.'
            : 'Pay online, then show your collection code to café staff. Your orders stay private in this browser.'}
        </p>
        <form className="order-form" onSubmit={buy}>
          <label>Quantity<input type="number" min={1} max={listing.quantity_available} step={1} required disabled={busy || listing.quantity_available === 0} value={Number.isFinite(quantity) ? quantity : ''} onChange={event => setQuantity(event.target.valueAsNumber)} /></label>
          <p>Total <strong>{euros(Number.isInteger(quantity) ? quantity * listing.price_cents : 0)}</strong></p>
          <button type="submit" className="primary-button" disabled={busy || !Number.isInteger(quantity) || quantity < 1 || quantity > listing.quantity_available || quantity * listing.price_cents < 50}>
            {busy ? 'Opening Stripe Checkout…' : listing.quantity_available === 0 ? 'Unavailable' : 'Buy & Collect'} <Icon name="arrow" />
          </button>
          <p className="dialog-note">Test payments only · No delivery</p>
          {quantity * listing.price_cents < 50 && <p>Online checkout requires a total of at least €0.50.</p>}
          {error && <p role="alert" className="inline-error">{error} <Link to="/orders">Check My Orders</Link> before starting another checkout.</p>}
        </form>
      </div>
    </dialog>
  )
}
