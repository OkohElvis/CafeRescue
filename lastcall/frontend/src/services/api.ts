import type { BrowserSession, CheckoutResponse, ClassificationResult, HealthResponse, ListingsResponse, Order, OrdersResponse, PhotoUploadResponse, PiInboxResponse, PriceSuggestions, PublishListingsRequest, SingleListingResponse } from '../types/api'

const API_URL = (
  import.meta.env.VITE_API_URL?.trim() || 'http://localhost:8000/api'
).replace(/\/+$/, '')

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers, credentials: 'include' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Could not reach LastCall. Check your connection and try again.')
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
    throw new Error(
      typeof detail === 'string' ? detail : 'Could not complete the request. Please try again.',
    )
  }

  try {
    return (await response.json()) as T
  } catch {
    throw new Error('LastCall returned an unexpected response. Please try again.')
  }
}

// Share in-flight requests across mounts (including React StrictMode). Completed
// classifications are cached by the backend, rather than retained indefinitely here.
const classifications = new Map<string, Promise<ClassificationResult>>()
const priceResearch = new Map<string, Promise<PriceSuggestions>>()

// Coalesce initial session creation so concurrent components share one owner.
let sessionRequest: Promise<BrowserSession> | null = null
function getSession(): Promise<BrowserSession> {
  if (!sessionRequest) sessionRequest = request<BrowserSession>('/session', { method: 'POST' }).finally(() => { sessionRequest = null })
  return sessionRequest
}

async function privateRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  await getSession()
  return request<T>(path, options)
}

const json = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

function classifyPhoto(id: string): Promise<ClassificationResult> {
  const existing = classifications.get(id)
  if (existing) return existing
  const controller = new AbortController()
  const timeout = globalThis.setTimeout(() => controller.abort(), 65_000)
  const pending = request<ClassificationResult>(`/photos/${encodeURIComponent(id)}/classify`, {
    method: 'POST', signal: controller.signal,
  }).catch((cause: unknown) => {
    if (controller.signal.aborted) throw new Error('AI classification timed out. Retry or add food manually.')
    throw cause
  }).finally(() => {
    globalThis.clearTimeout(timeout)
    classifications.delete(id)
  })
  classifications.set(id, pending)
  return pending
}

function researchPrices(id: string): Promise<PriceSuggestions> {
  const existing = priceResearch.get(id)
  if (existing) return existing
  const controller = new AbortController()
  const timeout = globalThis.setTimeout(() => controller.abort(), 75_000)
  const pending = request<PriceSuggestions>(`/photos/${encodeURIComponent(id)}/prices`, {
    method: 'POST', signal: controller.signal,
  }).catch((cause: unknown) => {
    if (controller.signal.aborted) throw new Error('Dublin price research timed out. Enter prices manually or retry.')
    throw cause
  }).finally(() => {
    globalThis.clearTimeout(timeout)
    priceResearch.delete(id)
  })
  priceResearch.set(id, pending)
  return pending
}

export const api = {
  getSession,
  staffLogin: (accessCode: string) => privateRequest<BrowserSession>('/staff/login', json({ access_code: accessCode })),
  staffLogout: () => privateRequest<BrowserSession>('/staff/logout', { method: 'POST' }),
  createCheckout: (listingId: string, quantity: number, requestId: string) => privateRequest<CheckoutResponse>('/checkout/create-session', json({ listing_id: listingId, quantity, request_id: requestId })),
  getOrders: (signal?: AbortSignal) => privateRequest<OrdersResponse>('/orders', { signal }),
  getOrder: (id: string, signal?: AbortSignal) => privateRequest<Order>(`/orders/${encodeURIComponent(id)}`, { signal }),
  retryCheckout: (id: string) => privateRequest<CheckoutResponse>(`/orders/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  cancelOrder: (id: string) => privateRequest<Order>(`/orders/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  getStaffOrders: (signal?: AbortSignal) => privateRequest<OrdersResponse>('/staff/orders', { signal }),
  collectOrder: (id: string, code: string) => privateRequest<Order>(`/orders/${encodeURIComponent(id)}/collect`, json({ collection_code: code })),
  classifyPhoto,
  researchPrices,
  getPiInbox: (signal?: AbortSignal) => request<PiInboxResponse>('/pi/photos', { signal }),
  dismissPiPhoto: (id: string) => request<{ photo_id: string; dismissed: true }>(`/pi/photos/${encodeURIComponent(id)}/dismiss`, { method: 'POST' }),
  getHealth: (signal?: AbortSignal) => request<HealthResponse>('/health', { signal }),
  getListings: (signal?: AbortSignal) =>
    request<ListingsResponse>('/listings', { signal }),
  publishListings: (body: PublishListingsRequest, signal?: AbortSignal) =>
    request<ListingsResponse>('/listings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body), signal,
    }),
  updateStock: (id: string, quantity: number, expectedQuantity: number, signal?: AbortSignal) =>
    request<SingleListingResponse>(`/listings/${encodeURIComponent(id)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ quantity_available: quantity, expected_quantity: expectedQuantity }), signal,
    }),
  uploadPhoto: (file: File, signal?: AbortSignal) => {
    const body = new FormData()
    body.append('file', file)
    // The browser sets the multipart Content-Type and boundary for FormData.
    return request<PhotoUploadResponse>('/photos', { method: 'POST', body, signal })
  },
  getPhotoUrl: (id: string) => `${API_URL}/photos/${encodeURIComponent(id)}/image`,
}
