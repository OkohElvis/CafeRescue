import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import Icon from '../components/Icon'
import PublishReview from '../components/PublishReview'
import { api } from '../services/api'
import { processPiBatch } from '../services/piBatch'
import type { PiInboxPhoto, PiInboxResponse } from '../types/api'

export default function PiUploadsPage() {
  const [inbox, setInbox] = useState<PiInboxResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [failures, setFailures] = useState<Record<string, string>>({})
  const [review, setReview] = useState<{ entry: PiInboxPhoto; manual: boolean } | null>(null)
  const [publishing, setPublishing] = useState(false)
  const [running, setRunning] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [progress, setProgress] = useState<{ completed: number; total: number } | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [dismissing, setDismissing] = useState<string | null>(null)
  const stop = useRef(false)
  const processing = useRef(false)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false; stop.current = true }
  }, [])

  useEffect(() => {
    if (running || review) return
    const controller = new AbortController()
    let loading = false
    async function load() {
      if (loading) return
      loading = true
      try {
        const data = await api.getPiInbox(controller.signal)
        if (!controller.signal.aborted) {
          setInbox(data)
          setError(null)
          // Another staff session may have finished or published a failed photo.
          const queuedIds = new Set(data.photos.filter(entry => entry.status === 'queued').map(entry => entry.photo.id))
          setFailures(current => Object.fromEntries(Object.entries(current).filter(([id]) => queuedIds.has(id))))
        }
      } catch (cause) {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load Pi photos.')
      } finally { loading = false }
    }
    void load()
    const timer = window.setInterval(() => { if (!document.hidden) void load() }, 10_000)
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [refresh, running, review])

  async function processPending() {
    if (processing.current || !inbox || dismissing) return
    const ids = inbox.photos.filter(entry => entry.status === 'queued').map(entry => entry.photo.id)
    if (!ids.length) return
    processing.current = true
    stop.current = false
    setRunning(true)
    setStopping(false)
    setProgress({ completed: 0, total: ids.length })
    setFailures({})
    try {
      await processPiBatch(ids, outcome => {
        if (!mounted.current) return
        setProgress(current => current && { ...current, completed: current.completed + 1 })
        if (outcome.result) {
          const count = outcome.result.items.length
          setInbox(current => current && { ...current, photos: current.photos.map(entry => entry.photo.id === outcome.photoId
            ? { ...entry, status: count ? 'ready' : 'no_food', detected_products: count } : entry) })
        } else {
          setFailures(current => ({ ...current, [outcome.photoId]: outcome.error }))
        }
      }, () => stop.current)
    } finally {
      processing.current = false
      if (mounted.current) { setRunning(false); setStopping(false) }
    }
  }

  async function dismiss(id: string) {
    if (running || dismissing) return
    setDismissing(id)
    try {
      await api.dismissPiPhoto(id)
      if (mounted.current) {
        setInbox(current => current && { ...current, total: current.total - 1, photos: current.photos.filter(entry => entry.photo.id !== id) })
        setRefresh(value => value + 1)
      }
    } catch (cause) {
      if (mounted.current) setError(cause instanceof Error ? cause.message : 'Could not dismiss photo.')
    } finally { if (mounted.current) setDismissing(null) }
  }

  function backToInbox() { setReview(null); setPublishing(false); setRefresh(value => value + 1) }
  const queued = inbox?.photos.filter(entry => entry.status === 'queued').length ?? 0

  if (review) return <section className="capture-page">
    <button type="button" className="subtle-button" disabled={publishing} onClick={backToInbox}>← Back to Pi uploads</button>
    <h1>Review Pi photo</h1>
    <div className="capture-preview"><img src={api.getPhotoUrl(review.entry.photo.id)} alt="Food uploaded from the Raspberry Pi" /><p>{review.entry.photo.filename}</p></div>
    <PublishReview key={review.entry.photo.id} photo={review.entry.photo} manual={review.manual} onBusyChange={setPublishing} onReset={backToInbox} resetLabel="Back to Pi uploads" />
  </section>

  return <section className="capture-page">
    <Link to="/staff/capture" className="section-link capture-back">← Back to capture</Link>
    <span className="eyebrow"><Icon name="image" /> RASPBERRY PI</span>
    <h1>Pi uploads</h1>
    <p className="section-description">Photos sent by your Raspberry Pi arrive here. Process the batch, then review quantities and prices for each photo before publishing.</p>
    <div className="capture-panel">
      <div className="dashboard-section-heading"><h2>Received photos{inbox ? ` (${inbox.total})` : ''}</h2><button type="button" className="subtle-button" onClick={() => setRefresh(value => value + 1)} disabled={running || !!dismissing}>Refresh</button></div>
      {inbox && !inbox.device_configured && <p role="status" className="classification-notice">Pi uploads need setup. Set the private PI_UPLOAD_TOKEN in the backend and on the Pi. Existing photos can still be reviewed.</p>}
      {!inbox && !error && <p role="status">Loading Pi photos…</p>}
      {error && <p role="alert" className="inline-error">{error}</p>}
      {inbox?.total === 0 && <div className="capture-empty"><Icon name="image" /><h3>Waiting for a Pi photo</h3><p>Send a camera image to the Pi upload endpoint. This inbox refreshes every 10 seconds.</p></div>}
      {!!inbox?.total && <>
        <div className="capture-actions">
          <button type="button" className="primary-button" disabled={running || !!dismissing || !queued} onClick={() => void processPending()}>{running ? 'Processing photos…' : `Process ${queued} queued ${queued === 1 ? 'photo' : 'photos'}`} <Icon name="arrow" /></button>
          {running && <button type="button" className="secondary-button" disabled={stopping} onClick={() => { stop.current = true; setStopping(true) }}>{stopping ? 'Stopping after current photo…' : 'Stop after current photo'}</button>}
        </div>
        <p className="capture-device-note">Keep this page open while processing. Completed results are saved. Review each capture separately and dismiss repeated views of the same stock to avoid counting food twice.</p>
        {progress && <p role="status" className="section-description">{progress.completed} of {progress.total} photos processed{running ? '…' : '. Review results below; failed photos can be retried or entered manually.'}</p>}
        {inbox.total > inbox.photos.length && <p className="section-description">Showing the oldest {inbox.photos.length} photos. Publish or dismiss them to see the next batch.</p>}
        <div className="pi-inbox">{inbox.photos.map(entry => {
          const failure = failures[entry.photo.id]
          const ready = entry.status === 'ready' || entry.status === 'no_food'
          const status = failure ? 'Classification failed' : entry.status === 'ready' ? `${entry.detected_products} food products · ready to review` : entry.status === 'no_food' ? 'No food detected' : entry.status === 'processing' ? 'Classification in progress' : 'Queued for classification'
          return <article className="pi-photo" key={entry.photo.id}>
            <img src={api.getPhotoUrl(entry.photo.id)} alt={`Pi upload: ${entry.photo.filename}`} loading="lazy" />
            <div><h3>{entry.photo.filename}</h3><time dateTime={entry.received_at}>{new Date(entry.received_at).toLocaleString('en-IE')}</time><p>{status}</p>
              {failure && <p className="inline-error" role="alert">{failure}</p>}
              <div className="capture-actions"><button type="button" className="secondary-button" disabled={running || !!dismissing} onClick={() => setReview({ entry, manual: !ready })}>{ready ? 'Review & publish' : 'Add food manually'}</button><button type="button" className="subtle-button" disabled={running || !!dismissing} onClick={() => void dismiss(entry.photo.id)}>{dismissing === entry.photo.id ? 'Dismissing…' : 'Dismiss'}</button></div>
            </div>
          </article>
        })}</div>
      </>}
    </div>
  </section>
}
