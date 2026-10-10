import { useEffect, useRef } from 'react'
import type { Listing } from '../types/api'
import { demoPhoto, formatPrice, isDemoListing, listingName } from '../utils/listings'
import Icon from './Icon'
import { api } from '../services/api'

export default function OfferDialog({ listing, onClose }: { listing: Listing; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const photo = listing.photo_id ? api.getPhotoUrl(listing.photo_id) : demoPhoto(listing)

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
        <div className="dialog-collection"><Icon name="pin" /><div><strong>UCD Belfield · Campus Hub</strong><span>{listing.quantity_available} available · Pay at the café counter</span></div></div>
        <p className="dialog-note">
          {isDemoListing(listing)
            ? 'This is a sample offer for the Café Rescue prototype.'
            : 'Show this offer to café staff to check availability and pay at the counter. Viewing an offer does not reserve it.'}
        </p>
        <button type="button" className="primary-button" onClick={onClose}>Back to offers <Icon name="arrow" /></button>
      </div>
    </dialog>
  )
}
