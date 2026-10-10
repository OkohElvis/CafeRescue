export interface HealthResponse {
  status: 'ok'
  service: 'lastcall-api'
}

export interface Listing {
  id: string
  name: string
  description: string
  quantity_available: number
  price_cents: number
  currency: string
  photo_id: string | null
  created_at: string // ISO 8601 UTC timestamp
}

export interface ListingsResponse {
  listings: Listing[]
  total: number
}

export interface Photo {
  id: string
  filename: string
  content_type: 'image/jpeg' | 'image/png' | 'image/webp'
  size_bytes: number
}

export interface ListingInput {
  name: string
  description: string
  quantity_available: number
  price_cents: number
  currency: 'eur'
}

export interface PublishListingsRequest {
  photo_id: string
  items: ListingInput[]
}

export interface SingleListingResponse {
  listing: Listing
}

export interface PhotoUploadResponse {
  photo: Photo
}
