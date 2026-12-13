import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent } from 'react'
import { Link } from 'react-router'
import Icon from '../components/Icon'
import PublishReview from '../components/PublishReview'
import { api } from '../services/api'
import type { Photo } from '../types/api'

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024
const MAX_IMAGE_PIXELS = 50_000_000
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']

interface SelectedPhoto {
  file: File
  previewUrl: string
}

export default function CapturePage() {
  const inputRef = useRef<HTMLInputElement>(null)
  const cameraRef = useRef<HTMLInputElement>(null)
  const uploadController = useRef<AbortController | null>(null)
  const [selected, setSelected] = useState<SelectedPhoto | null>(null)
  const [previewReady, setPreviewReady] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [publishing, setPublishing] = useState(false)
  const [uploaded, setUploaded] = useState<Photo | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    return () => {
      if (selected) URL.revokeObjectURL(selected.previewUrl)
    }
  }, [selected])

  useEffect(() => () => uploadController.current?.abort(), [])

  function choosePhoto(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // Allow selecting the same file again after clearing it.
    if (!file) return

    if (
      (file.type && !PHOTO_TYPES.includes(file.type)) ||
      (!file.type && !/\.(jpe?g|png|webp)$/i.test(file.name))
    ) {
      setError('Choose a JPEG, PNG or WebP photo. Export HEIC photos as JPEG first.')
      return
    }
    if (file.size === 0) {
      setError('The photo is empty. Choose another file.')
      return
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError('Choose a photo smaller than 10 MB.')
      return
    }

    setError(null)
    setUploaded(null)
    setPreviewReady(false)
    setSelected({ file, previewUrl: URL.createObjectURL(file) })
  }

  function clearSelection() {
    setSelected(null)
    setPreviewReady(false)
    setUploaded(null)
    setError(null)
  }

  async function uploadPhoto() {
    if (!selected || !previewReady || uploaded || uploadController.current) return
    const controller = new AbortController()
    uploadController.current = controller
    setUploading(true)
    setError(null)
    const timeout = window.setTimeout(() => controller.abort('timeout'), 60_000)

    try {
      const response = await api.uploadPhoto(selected.file, controller.signal)
      if (!controller.signal.aborted) setUploaded(response.photo)
    } catch (cause) {
      if (controller.signal.reason === 'timeout') {
        setError('The upload took too long. Check your connection and try again.')
      } else if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : 'Upload failed. Please try again.')
      }
    } finally {
      window.clearTimeout(timeout)
      uploadController.current = null
      if (!controller.signal.aborted || controller.signal.reason === 'timeout') {
        setUploading(false)
      }
    }
  }

  const busy = uploading || publishing

  return (
    <section className="capture-page">
      <Link to="/staff" className="section-link capture-back">← Back to dashboard</Link>
      <span className="eyebrow"><Icon name="camera" /> A PHOTO. A LITTLE RESCUE.</span>
      <h1>Capture today’s leftovers</h1>
      <p className="section-description">Take a photo or choose one from your library. AI will suggest the visible food products. Review each item, confirm quantities and prices, then publish.</p>
      <div className="capture-progress" aria-label="Add food steps"><span className={!uploaded ? 'current-step' : ''}><b>1</b> Food photo</span><span className={uploaded ? 'current-step' : ''}><b>2</b> Review & publish</span></div>

      <div className="capture-panel">
        <div className="dashboard-section-heading"><h2>Your food photo</h2><span className="section-meta">{uploaded ? 'Uploaded' : 'Step 1 of 2'}</span></div>
        <p id="photo-help" className="section-description">JPEG, PNG or WebP, up to 10 MB and 50 megapixels. Export HEIC photos as JPEG first.</p>
        <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" aria-label="Choose food photo from library" aria-describedby="photo-help" onChange={choosePhoto} disabled={busy} className="hidden" />
        <input ref={cameraRef} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" aria-label="Take a food photo" aria-describedby="photo-help" onChange={choosePhoto} disabled={busy} className="hidden" />

        {!selected && <div className="capture-empty"><span><Icon name="camera" /></span><h3>Give the whole batch its moment.</h3><p>Keep every food item visible and well lit. You can add several food types from one photo.</p></div>}
        <div className="capture-actions">
          <button type="button" className="primary-button" onClick={() => cameraRef.current?.click()} disabled={busy}><Icon name="camera" />{selected ? 'Retake photo' : 'Take a photo'}</button>
          <button type="button" className="secondary-button" onClick={() => inputRef.current?.click()} disabled={busy}><Icon name="image" />{selected ? 'Replace photo' : 'Choose from library'}</button>
          {!selected && <Link to="/staff/capture/pi" className="secondary-button"><Icon name="image" /> Receive from Raspberry Pi</Link>}
          {selected && <button type="button" className="subtle-button" onClick={clearSelection} disabled={busy}>Clear selection</button>}
        </div>
        {!selected && <p className="capture-device-note">On supported phones, “Take a photo” opens the rear camera. On a computer, choose a saved photo.</p>}

        {selected && (
          <div className="capture-preview">
            <img
              key={selected.previewUrl}
              src={selected.previewUrl}
              alt="Selected food photo"
              onLoad={(event) => {
                const image = event.currentTarget
                if (image.naturalWidth * image.naturalHeight > MAX_IMAGE_PIXELS) {
                  setError('Choose a photo with at most 50 megapixels.')
                  setPreviewReady(false)
                } else {
                  setPreviewReady(true)
                }
              }}
              onError={() => {
                setPreviewReady(false)
                setError('This photo cannot be previewed. Choose a readable JPEG, PNG or WebP.')
              }}
            />
            <p>{selected.file.name} · {(selected.file.size / (1024 * 1024)).toFixed(2)} MB</p>
            {!uploaded && <button type="button" onClick={uploadPhoto} disabled={!previewReady || busy} className="primary-button">{uploading ? 'Uploading…' : 'Upload & review'} <Icon name="arrow" /></button>}
          </div>
        )}
        {uploading && <p role="status" className="section-description">Uploading your photo…</p>}
        {error && <p role="alert" className="inline-error">{error}</p>}
        {uploaded && <p role="status" className="photo-saved"><Icon name="check" /> Photo saved. <a href={api.getPhotoUrl(uploaded.id)} target="_blank" rel="noopener noreferrer">View uploaded photo</a></p>}
      </div>
      {uploaded && <PublishReview key={uploaded.id} photo={uploaded} onBusyChange={setPublishing} onReset={clearSelection} />}
    </section>
  )
}
