import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import Icon from '../components/Icon'
import type { IconName } from '../components/Icon'
import StockRow from '../components/StockRow'
import StaffOrders from '../components/StaffOrders'
import { api } from '../services/api'
import type { Listing, ListingsResponse } from '../types/api'
import { demoPhoto, isDemoListing, listingName } from '../utils/listings'

function StatCard({ label, value, note, icon, accent = false }: { label: string; value: string; note: string; icon: IconName; accent?: boolean }) {
  return <article className={`dashboard-stat ${accent ? 'stat-green' : ''}`}><div className="stat-heading"><h3>{label}</h3><span><Icon name={icon} /></span></div><strong>{value}</strong><p>{note}</p></article>
}

export default function DashboardPage() {
  const [data, setData] = useState<ListingsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(true)
  const [attempt, setAttempt] = useState(0)
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null)
  const [notice, setNotice] = useState('')
  const version = useRef(0)

  useEffect(() => {
    let controller: AbortController | null = null
    async function load() {
      controller?.abort()
      const request = new AbortController()
      controller = request
      const currentVersion = ++version.current
      setRefreshing(true)
      try {
        const result = await api.getListings(request.signal)
        if (!request.signal.aborted && version.current === currentVersion) {
          setData(result)
          setError(null)
          setUpdatedAt(new Date())
        }
      } catch (cause) {
        if (!request.signal.aborted && version.current === currentVersion) setError(cause instanceof Error ? cause.message : 'Could not load the dashboard.')
      } finally {
        if (!request.signal.aborted) setRefreshing(false)
      }
    }
    void load()
    const interval = window.setInterval(() => { if (!document.hidden) void load() }, 30_000)
    return () => { controller?.abort(); window.clearInterval(interval) }
  }, [attempt])

  function onUpdated(listing: Listing) {
    ++version.current // An older refresh must not overwrite newly saved stock.
    setData((current) => current && ({ ...current, listings: current.listings.map((item) => item.id === listing.id ? listing : item) }))
    setNotice(`${listingName(listing)} stock updated to ${listing.quantity_available}.`)
  }

  const listings = data?.listings ?? []
  const available = listings.filter((listing) => listing.quantity_available > 0)
  const portions = available.reduce((sum, listing) => sum + listing.quantity_available, 0)
  const today = new Date().toLocaleDateString('en-IE', { timeZone: 'Europe/Dublin' })
  const listedToday = listings.filter((listing) => new Date(listing.created_at).toLocaleDateString('en-IE', { timeZone: 'Europe/Dublin' }) === today).length
  const photographed = listings.find((listing) => listing.photo_id)
  const sample = listings.find((listing) => demoPhoto(listing))
  const photo = photographed?.photo_id ? api.getPhotoUrl(photographed.photo_id) : sample ? demoPhoto(sample) : null
  const hour = Number(new Intl.DateTimeFormat('en-GB', { hour: 'numeric', hourCycle: 'h23', timeZone: 'Europe/Dublin' }).format(new Date()))
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const count = (value: number) => data ? String(value) : '—'

  return (
    <div className="staff-dashboard">
      <section className="shift-hero" aria-labelledby="dashboard-title">
        <Icon name="leaf" className="hero-leaf" />
        <div className="shift-topline"><span className="shift-badge"><span className="status-dot" /> SHIFT RESCUE PROTOCOL</span><span>Snap. Save. Savour.</span></div>
        <h1 id="dashboard-title">{greeting}, team</h1>
        <p>A little less waste starts here.<br />UCD Belfield · Campus Hub</p>
        <Link to="/staff/capture" className="scan-cta"><span className="scan-cta-icon"><Icon name="camera" /></span><span><strong>Capture today’s leftovers</strong><small>Take a photo, review & publish</small></span><span className="scan-cta-arrow">Add <Icon name="arrow" /></span></Link>
        <div className="capture-ready"><span className="status-dot" /> Phone camera or photo library <span>· Staff reviewed</span></div>
        <Link to="/staff/capture/pi" className="pi-dashboard-link"><Icon name="image" /> Receive from Raspberry Pi <Icon name="arrow" /></Link>
      </section>

      <div className="workspace-banner"><span className="workspace-seal"><Icon name="check" /></span><div><strong>Your café workspace</strong><span>One café. Every good bite counts.</span></div><span className="workspace-role">Staff</span></div>

      <section aria-labelledby="stream-title">
        <div className="dashboard-section-heading"><h2 id="stream-title">Today’s rescue stream</h2><button type="button" className="refresh-dashboard" onClick={() => setAttempt((value) => value + 1)} disabled={refreshing}><Icon name="refresh" />{refreshing ? 'Syncing…' : 'Refresh'}</button></div>
        {error && <div role="alert" className="dashboard-error">{data && <strong>Showing the last loaded stock. </strong>}{error}<button type="button" className="subtle-button" onClick={() => setAttempt((value) => value + 1)}>Try again</button></div>}
        <div className="dashboard-stats" aria-busy={refreshing}>
          <StatCard label="Live offers" value={count(available.length)} note="On the student app" icon="store" />
          <StatCard label="Available surplus" value={count(portions)} note="Portions ready for pickup" icon="bag" />
          <StatCard label="Listed today" value={count(listedToday)} note="Food offers published today" icon="upload" />
          <StatCard label="Sold-out offers" value={count(listings.length - available.length)} note="No portions remaining" icon="leaf" accent />
        </div>
        <p className="dashboard-sync-note">{updatedAt ? `Updated ${updatedAt.toLocaleTimeString('en-IE', { hour: '2-digit', minute: '2-digit' })} · Refreshes every 30 seconds` : 'Connecting to your café…'}{listings.some(isDemoListing) && ' · Includes demo offers'}</p>
      </section>

      <div className="dashboard-columns">
        <section className="dashboard-photo-section" aria-labelledby="display-title">
          <div className="dashboard-section-heading"><h2 id="display-title">{photographed ? 'Latest food photo' : 'Your display station'}</h2><span className="section-meta">{photographed ? 'Staff upload' : 'Photo to offer'}</span></div>
          <div className="display-card">
            <div className="display-photo">
              {photo ? <img src={photo} alt={photographed ? `Uploaded food photo for ${listingName(photographed)}` : 'Illustrative demo pastry photo'} /> : <div className="display-photo-empty"><Icon name="camera" /><span>Your next rescue starts with a photo</span></div>}
              <span className="display-photo-label"><span className="status-dot" />{photographed ? 'Uploaded photo' : photo ? 'Demo photo' : 'Ready for your photo'}</span>
              <Link to="/staff/capture" className="display-photo-action"><Icon name="camera" /> Add a food photo <Icon name="arrow" /></Link>
            </div>
            <div className="display-workflow"><div><span>CAPTURE</span><strong>Snap</strong></div><div><span>STAFF CHECK</span><strong>Review</strong></div><div><span>STUDENT APP</span><strong>Publish</strong></div></div>
          </div>
        </section>

        <section id="current-offers" className="dashboard-inventory" aria-labelledby="inventory-title">
          <div className="dashboard-section-heading"><h2 id="inventory-title">On the student app</h2><span className="section-meta">Manage stock</span></div>
          <div className="dashboard-panel">
            {!data && <p className="dashboard-empty" role="status">{error ? 'Offers could not be loaded.' : 'Loading your café’s offers…'}</p>}
            {data && listings.length === 0 && <div className="dashboard-empty"><Icon name="bag" /><h3>Your first rescue is one photo away.</h3><p>Add food to start filling your student marketplace.</p><Link to="/staff/capture" className="primary-button">Add food <Icon name="plus" /></Link></div>}
            {listings.length > 0 && <ul className="stock-list">{[...listings].sort((a, b) => Number(a.quantity_available === 0) - Number(b.quantity_available === 0)).map((listing) => <StockRow key={listing.id} listing={listing} onUpdated={onUpdated} />)}</ul>}
          </div>
          <p className="stock-notice" role="status">{notice}</p>
        </section>
      </div>

      <StaffOrders />

      <section aria-labelledby="activity-title">
        <div className="dashboard-section-heading"><h2 id="activity-title">Recently published</h2><Link to="/staff/capture" className="section-link">Add food <Icon name="plus" /></Link></div>
        <div className="dashboard-panel recent-activity">
          {listings.length === 0 && <p className="section-description">{data ? 'Newly published food will appear here.' : 'Your latest offers will appear once loaded.'}</p>}
          {listings.slice(0, 3).map((listing) => <article className="activity-row" key={listing.id}><span className={`activity-icon ${listing.photo_id ? 'activity-mint' : ''}`}><Icon name={listing.photo_id ? 'camera' : 'store'} /></span><div><h3>{listingName(listing)}</h3><p>{listing.quantity_available} available now · {isDemoListing(listing) ? 'Demo offer' : 'Published to student marketplace'}</p><span className="activity-tag">{listing.photo_id ? 'Photo attached' : 'Café offer'}</span></div><time dateTime={listing.created_at}>{new Date(listing.created_at).toLocaleDateString('en-IE', { day: 'numeric', month: 'short', timeZone: 'Europe/Dublin' })}</time></article>)}
        </div>
      </section>
      <div className="sustainability-card"><span><Icon name="leaf" /></span><div><strong>Small actions. A better campus.</strong><p>{data ? `${portions} portions currently available for a second chance.` : 'Give good food a second chance.'}</p></div><Icon name="sparkles" /></div>
    </div>
  )
}
