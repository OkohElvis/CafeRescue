import type { Listing } from '../types/api'

export type Category = 'all' | 'bakery' | 'savoury' | 'other'

export const categories: { id: Category; label: string }[] = [
  { id: 'all', label: 'All live drops' },
  { id: 'bakery', label: 'Bakery & pastries' },
  { id: 'savoury', label: 'Sandwiches & savoury' },
  { id: 'other', label: 'Café favourites' },
]

export function listingCategory(listing: Listing): Exclude<Category, 'all'> {
  const category = listing.category?.toLowerCase() || ''
  if (/sandwich|savoury|prepared meal/.test(category)) return 'savoury'
  if (/bakery|pastr/.test(category)) return 'bakery'
  if (category && category !== 'other') return 'other'
  const name = listing.name.toLowerCase()
  if (/sandwich|focaccia|panini|wrap|salad|soup|quiche/.test(name)) return 'savoury'
  if (/croissant|muffin|brownie|pastry|bread|cookie|cake|scone|danish|bun/.test(name)) return 'bakery'
  return 'other'
}

export function isDemoListing(listing: Listing): boolean {
  return /^demo\s*[—–:-]/i.test(listing.name)
}

export function listingName(listing: Listing): string {
  return listing.name.replace(/^demo\s*[—–:-]\s*/i, '')
}

export function demoPhoto(listing: Listing): string | null {
  // Illustrative assets are only used for the clearly labelled demo listings.
  if (!isDemoListing(listing)) return null
  const name = listing.name.toLowerCase()
  if (name.includes('croissant')) return '/images/demo-croissant.png'
  if (name.includes('muffin')) return '/images/demo-muffin.png'
  if (name.includes('sandwich') || name.includes('focaccia')) return '/images/demo-sandwich.png'
  return null
}

export function formatPrice(listing: Listing): string {
  return new Intl.NumberFormat('en-IE', {
    style: 'currency',
    currency: listing.currency.toUpperCase(),
  }).format(listing.price_cents / 100)
}
