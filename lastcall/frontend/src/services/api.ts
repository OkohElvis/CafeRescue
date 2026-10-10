import type { HealthResponse, ListingsResponse, PhotoUploadResponse, PublishListingsRequest, SingleListingResponse } from '../types/api'

const API_URL = (
  import.meta.env.VITE_API_URL?.trim() || 'http://localhost:8000/api'
).replace(/\/+$/, '')

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers })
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

export const api = {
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
