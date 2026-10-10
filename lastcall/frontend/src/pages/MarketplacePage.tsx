import { useEffect, useState } from 'react'
import Icon from '../components/Icon'
import ListingCard from '../components/ListingCard'
import OfferDialog from '../components/OfferDialog'
import { api } from '../services/api'
import type { Listing, ListingsResponse } from '../types/api'
import { categories, listingCategory } from '../utils/listings'
import type { Category } from '../utils/listings'

type MarketplaceState =
  | { status: 'loading' }
  | { status: 'success'; data: ListingsResponse }
  | { status: 'error' }

export default function MarketplacePage() {
  const [state, setState] = useState<MarketplaceState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [category, setCategory] = useState<Category>('all')
  const [selectedOffer, setSelectedOffer] = useState<Listing | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    api.getListings(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setState({ status: 'success', data }) },
      () => { if (!controller.signal.aborted) setState({ status: 'error' }) },
    )
    return () => controller.abort()
  }, [attempt])

  useEffect(() => {
    let controller: AbortController | null = null
    const refresh = () => {
      if (document.hidden) return
      controller?.abort(); const current = new AbortController(); controller = current
      api.getListings(current.signal).then(data => {
        if (!current.signal.aborted) setState({ status: 'success', data })
      }, () => { /* Keep the last display; checkout always verifies current stock. */ })
    }
    const timer = window.setInterval(refresh, 10_000)
    window.addEventListener('focus', refresh)
    return () => { controller?.abort(); window.clearInterval(timer); window.removeEventListener('focus', refresh) }
  }, [])

  const listings = state.status === 'success' ? state.data.listings : []
  const available = listings.filter((listing) => listing.quantity_available > 0)
  const portions = available.reduce((total, listing) => total + listing.quantity_available, 0)
  const filters = categories.filter(({ id }) =>
    id === 'all' || listings.some((listing) => listingCategory(listing) === id),
  )
  const activeCategory = filters.some(({ id }) => id === category) ? category : 'all'
  const visibleListings = listings
    .filter((listing) => activeCategory === 'all' || listingCategory(listing) === activeCategory)
    .sort((a, b) => Number(a.quantity_available === 0) - Number(b.quantity_available === 0))

  return (
    <>
      <div className="location-row">
        <div className="location-pill"><Icon name="pin" /><strong>UCD Belfield</strong><span className="location-divider">·</span><span className="location-detail">Campus Hub</span></div>
        <button
          type="button"
          className="live-pill"
          onClick={() => setAttempt((value) => value + 1)}
          disabled={state.status === 'loading'}
          aria-label="Refresh available offers"
          title="Refresh offers"
        >
          <span className="status-dot" />
          {state.status === 'success' ? `${available.length} live ${available.length === 1 ? 'drop' : 'drops'}` : state.status === 'loading' ? 'Loading…' : 'Retry'}
          <Icon name="refresh" />
        </button>
      </div>

      <section className="marketplace-intro" aria-labelledby="marketplace-title">
        <div className="intro-copy">
          <span className="eyebrow"><Icon name="leaf" /> A little less waste. A lot to love.</span>
          <h1 id="marketplace-title">Good food.<br /><span>A second chance.</span></h1>
          <p>Save delicious campus surplus at feel-good prices. Buy online, collect at the café, and make a little difference.</p>
          <div className="intro-actions">
            <a href="#available-offers" className="primary-button">Explore offers <Icon name="arrow" /></a>
            <a href="#how-it-works" className="section-link">How it works <Icon name="arrow" /></a>
          </div>
        </div>
        <div className="impact-card">
          <span className="impact-icon"><Icon name="leaf" /></span>
          <div className="impact-copy">
            <strong>{state.status === 'success' && portions > 0 ? `${portions} portions, a second chance` : 'A little rescue. A big difference.'}</strong>
            <span>{state.status === 'success' ? `${available.length} campus ${available.length === 1 ? 'offer' : 'offers'} · Good food, less waste` : 'Your campus. A little less waste.'}</span>
          </div>
        </div>
      </section>

      <section id="available-offers" className="offers-section" aria-label="Available café offers">
        <div className="offers-heading"><h2>Fresh finds.</h2><p>Small prices. Good choices.</p></div>
        <div className="category-filters" role="group" aria-label="Filter food offers">
          {filters.map(({ id, label }) => (
            <button
              type="button"
              key={id}
              className={`category-pill ${activeCategory === id ? 'is-selected' : ''}`}
              aria-pressed={activeCategory === id}
              onClick={() => setCategory(id)}
            >
              {label}{id === 'all' && state.status === 'success' ? ` (${available.length})` : ''}
            </button>
          ))}
        </div>
        <div aria-live="polite" aria-busy={state.status === 'loading'}>
          {state.status === 'loading' && (
            <>
              <p className="sr-only" role="status">Finding your next good-food rescue…</p>
              <div className="offers-grid" aria-hidden="true">
                {[0, 1, 2].map((item) => <div className="offer-card skeleton-card" key={item}><div className="skeleton-photo" /><div className="skeleton-line" /><div className="skeleton-line short" /></div>)}
              </div>
            </>
          )}
          {state.status === 'error' && (
            <div role="alert" className="marketplace-state">
              <span className="state-icon"><Icon name="refresh" /></span>
              <h2>Our offers need a little refresh.</h2>
              <p>We couldn’t load the café’s listings. Please try again.</p>
              <button type="button" className="primary-button" onClick={() => setAttempt((value) => value + 1)}>Try again <Icon name="refresh" /></button>
            </div>
          )}
          {state.status === 'success' && visibleListings.length === 0 && (
            <div className="marketplace-state">
              <span className="state-icon"><Icon name="bag" /></span>
              <h2>Good things are worth waiting for.</h2>
              <p>{listings.length === 0 ? 'No food is available just yet. Check back for the café’s next drop.' : 'No offers in this category right now. Take a look at the other finds.'}</p>
              <button type="button" className="primary-button" onClick={() => listings.length === 0 ? setAttempt((value) => value + 1) : setCategory('all')}>
                {listings.length === 0 ? 'Check again' : 'See all offers'} <Icon name="arrow" />
              </button>
            </div>
          )}
          {state.status === 'success' && visibleListings.length > 0 && (
            <div className="offers-grid">
              {visibleListings.map((listing, index) => <ListingCard key={listing.id} listing={listing} onView={setSelectedOffer} priority={index === 0} />)}
            </div>
          )}
        </div>
      </section>

      <section id="how-it-works" className="how-it-works" aria-labelledby="how-title">
        <div className="how-heading"><div><span className="section-kicker">HOW IT WORKS</span><h2 id="how-title">A little rescue. As easy as 1, 2, 3.</h2></div><span className="how-icon"><Icon name="utensils" /></span></div>
        <ol className="rescue-steps">
          <li><span className="step-number">1</span><div><h3>Spot your next favourite</h3><p>Browse the café’s available surplus and find something delicious for less.</p></div></li>
          <li><span className="step-number">2</span><div><h3>Buy & collect</h3><p>Choose your quantity and complete a test payment with Stripe Checkout.</p></div></li>
          <li><span className="step-number">3</span><div><h3>Show your code. Enjoy.</h3><p>Find your collection code in My Orders and show it at the café counter.</p></div></li>
        </ol>
        <div className="how-badges"><span><Icon name="leaf" /> Small actions, less food waste</span><span><Icon name="check" /> Test payments · Campus pickup</span></div>
      </section>
      <p className="marketplace-signoff">Made for campus. Better for the planet. <Icon name="leaf" /></p>
      {selectedOffer && <OfferDialog key={selectedOffer.id} listing={listings.find(item => item.id === selectedOffer.id) || selectedOffer} onClose={() => setSelectedOffer(null)} />}
    </>
  )
}
