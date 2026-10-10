import { useState } from 'react'
import type { Listing } from '../types/api'
import { demoPhoto, formatPrice, isDemoListing, listingCategory, listingName } from '../utils/listings'
import Icon from './Icon'
import { api } from '../services/api'

interface ListingCardProps {
  listing: Listing
  onView: (listing: Listing) => void
  priority?: boolean
}

export default function ListingCard({ listing, onView, priority = false }: ListingCardProps) {
  const [imageFailed, setImageFailed] = useState(false)
  const photo = listing.photo_id ? api.getPhotoUrl(listing.photo_id) : demoPhoto(listing)
  const soldOut = listing.quantity_available === 0
  const lowStock = listing.quantity_available > 0 && listing.quantity_available <= 4
  const category = listingCategory(listing)

  return (
    <article className={`offer-card ${soldOut ? 'is-sold-out' : ''}`}>
      <div className="offer-photo">
        {photo && !imageFailed ? (
          <img
            src={photo}
            alt={`${listing.photo_id ? 'Café photo for' : 'Illustrative photo of'} ${listingName(listing).toLowerCase()}`}
            loading={priority ? 'eager' : 'lazy'}
            decoding="async"
            onError={() => setImageFailed(true)}
          />
        ) : (
          <div className="photo-placeholder"><Icon name="image" /><span>Food photo coming soon</span></div>
        )}
        {soldOut ? (
          <span className="sold-out-badge"><Icon name="clock" /> Sold out</span>
        ) : (
          <>
            <div className="photo-badges">
              <span className="offer-badge">{isDemoListing(listing) ? 'DEMO OFFER' : 'SURPLUS OFFER'}</span>
              <span className="stock-badge">
                {lowStock && <Icon name="flame" />}
                {lowStock ? `Only ${listing.quantity_available} left` : `${listing.quantity_available} available`}
              </span>
            </div>
            <div className="collection-strip">
              <span><Icon name="clock" /> Campus collection</span>
              <span>Pay at the counter</span>
            </div>
          </>
        )}
      </div>
      <div className="offer-heading">
        <h2>{listingName(listing)}</h2>
        <span className="offer-price">{formatPrice(listing)}</span>
      </div>
      <p className="offer-description">
        <span>{category === 'bakery' ? 'Campus bakery' : 'Campus café'} · </span>{listing.description}
      </p>
      <div className="offer-footer">
        <span className="waste-badge"><Icon name="leaf" /> {soldOut ? 'Every bite counts' : 'Good food, less waste'}</span>
        <button
          type="button"
          className="offer-action"
          onClick={() => onView(listing)}
          disabled={soldOut}
          aria-label={soldOut ? `${listingName(listing)} is sold out` : `View ${listingName(listing)} offer`}
        >
          {soldOut ? 'Unavailable' : 'View offer'}{!soldOut && <Icon name="arrow" />}
        </button>
      </div>
    </article>
  )
}
