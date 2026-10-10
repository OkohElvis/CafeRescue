export interface HealthResponse {
  status: 'ok'
  service: 'lastcall-api'
}

export interface Listing {
  id: string
  cafe_id: string
  cafe_name: string
  collection_location: string
  name: string
  description: string
  category: string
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
  category: string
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

export interface FoodDetection {
  name: string
  description: string
  category: string
  quantity_estimate: number | null
}

export interface ClassificationResult {
  items: FoodDetection[]
}

export interface MenuPrice {
  cafe_name: string
  product_name: string
  price_cents: number
  url: string
  evidence_quote: string
}

export interface ItemPriceSuggestion {
  item_index: number
  name: string
  average_price_cents: number | null
  samples: MenuPrice[]
  note: string
}

export interface PriceSuggestions {
  photo_id: string
  currency: 'eur'
  location: 'Dublin'
  researched_at: string
  items: ItemPriceSuggestion[]
}

export interface PiInboxPhoto {
  photo: Photo
  received_at: string
  status: 'queued' | 'processing' | 'ready' | 'no_food'
  detected_products: number | null
}

export interface PiInboxResponse {
  photos: PiInboxPhoto[]
  total: number
  device_configured: boolean
}

export interface BrowserSession {
  staff: boolean
  cafe_name: string
}

export interface CheckoutResponse {
  order_id: string
  checkout_url: string | null
}

export interface Order {
  id: string
  listing_id: string
  product_name: string
  photo_id: string | null
  cafe_name: string
  collection_location: string
  quantity: number
  total_price_cents: number
  currency: 'eur'
  status: 'pending_payment' | 'ready_for_collection' | 'collected' | 'cancelled' | 'expired' | 'payment_failed'
  collection_code: string | null
  created_at: string
  paid_at: string | null
  collected_at: string | null
  reservation_expires_at: string
  checkout_url: string | null
}

export interface OrdersResponse {
  orders: Order[]
  total: number
}
