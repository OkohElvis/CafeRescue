import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { createRequire } from 'node:module'
import ts from 'typescript'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'

// Compile just the checked modules for Node. Browser effects are not executed.
const output = resolve('.verification/staff-checks')
mkdirSync(output, { recursive: true })
writeFileSync(`${output}/package.json`, '{"type":"commonjs"}')
for (const file of ['services/piBatch.ts', 'pages/PiUploadsPage.tsx', 'components/Icon.tsx', 'components/OrderCard.tsx', 'components/StaffOrders.tsx', 'components/StaffGate.tsx', 'pages/OrdersPage.tsx', 'pages/OrderPage.tsx', 'components/PublishReview.tsx', 'components/StockRow.tsx', 'components/ListingCard.tsx', 'components/OfferDialog.tsx', 'components/Layout.tsx', 'pages/DashboardPage.tsx', 'pages/CapturePage.tsx', 'services/api.ts', 'utils/listings.ts', 'utils/checkout.ts']) {
  const target = `${output}/${file.replace(/\.tsx?$/, '.js')}`
  mkdirSync(dirname(target), { recursive: true })
  const code = ts.transpileModule(readFileSync(`src/${file}`, 'utf8'), { compilerOptions: {
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS,
    jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true,
  }}).outputText.replaceAll('import.meta.env', '({ VITE_API_URL: "http://cafe.test/api/" })')
  writeFileSync(target, code)
}
const require = createRequire(import.meta.url)
const { api } = require(`${output}/services/api.js`)
const { default: PublishReview, priceInCents, ReviewItems, detectionDrafts, confirmedItems, emptyItem, applyPriceSuggestions, editDraft } = require(`${output}/components/PublishReview.js`)
const ListingCard = require(`${output}/components/ListingCard.js`).default
const OfferDialog = require(`${output}/components/OfferDialog.js`).default
const DashboardPage = require(`${output}/pages/DashboardPage.js`).default
const CapturePage = require(`${output}/pages/CapturePage.js`).default
const render = component => renderToStaticMarkup(React.createElement(MemoryRouter, null, component))
let checks = 0

for (const [value, cents] of [['0', 0], ['0.01', 1], ['1.05', 105], ['1.5', 150], ['2.90', 290], ['10000', 1000000]]) assert.equal(priceInCents(value), cents)
for (const value of ['-1', '1.999', '1e2', '1,50', '', 'NaN', '10000.01']) assert.equal(priceInCents(value), null)
checks++

const payload = { photo_id: 'photo-id', items: [{ name: 'Muffin', description: '', category: 'Bakery', quantity_available: 4, price_cents: 105, currency: 'eur' }] }
let seen
const expected = { listings: [{ id: 'food-id', ...payload.items[0], photo_id: 'photo-id', created_at: '2026-10-10T10:00:00Z' }], total: 1 }
globalThis.fetch = async (url, options) => { seen = { url, options }; return new Response(JSON.stringify(expected), { status: 201 }) }
const published = await api.publishListings(payload)
assert.deepEqual(published, expected)
assert.equal(seen.url, 'http://cafe.test/api/listings')
assert.equal(seen.options.method, 'POST')
assert.equal(seen.options.headers.get('Content-Type'), 'application/json')
assert.deepEqual(JSON.parse(seen.options.body), payload)
checks++

const signal = new AbortController().signal
await api.updateStock('food-id', 0, 4, signal)
assert.equal(seen.url, 'http://cafe.test/api/listings/food-id')
assert.equal(seen.options.method, 'PATCH')
assert.equal(seen.options.signal, signal)
assert.deepEqual(JSON.parse(seen.options.body), { quantity_available: 0, expected_quantity: 4 })
checks++

globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Stock has changed. Refresh the dashboard and try again.' }), { status: 409 })
await assert.rejects(api.updateStock('food-id', 0, 4), /Stock has changed/)
checks++

const listing = expected.listings[0]
const card = render(React.createElement(ListingCard, { listing, onView() {} }))
assert.ok(card.includes('http://cafe.test/api/photos/photo-id/image'))
assert.ok(card.includes('€1.05') && card.includes('Only 4 left'))
assert.ok(!card.includes('Illustrative photo') && !card.includes('DEMO OFFER'))
const details = render(React.createElement(OfferDialog, { listing, onClose() {} }))
assert.ok(details.includes('http://cafe.test/api/photos/photo-id/image'))
checks++

const soldOut = render(React.createElement(ListingCard, { listing: { ...listing, quantity_available: 0 }, onView() {} }))
assert.ok(soldOut.includes('disabled=""') && soldOut.includes('Sold out'))
checks++

const capture = render(React.createElement(CapturePage))
assert.ok(capture.includes('capture="environment"'))
assert.ok(capture.includes('Take a photo') && capture.includes('Choose from library'))
const review = render(React.createElement(PublishReview, { photo: { id: 'photo-id' }, onBusyChange() {}, onReset() {} }))
assert.ok(review.includes('Checking the entire photo') && review.includes('Add food manually instead'))
checks++

const dashboard = render(React.createElement(DashboardPage))
assert.ok(dashboard.includes('href="/staff/capture"') && dashboard.includes('On the student app'))
assert.ok(dashboard.includes('Loading your café’s offers'))
assert.ok(!dashboard.includes('Pi-Cam Online') && !dashboard.includes('96.4%'))
checks++

// A/B: one group of identical items, or every distinct group in the image.
const detect = (name, quantity_estimate, category = 'Bakery') => ({ name, description: `Visible ${name}`, category, quantity_estimate })
const single = detectionDrafts([detect('Croissant', 5, 'Pastries')])
assert.equal(single.length, 1)
assert.equal(single[0].quantity, '5')
const products = [detect('Sandwich', 3, 'Sandwiches'), detect('Muffin', 2), detect('Croissant', 4, 'Pastries')]
const drafts = detectionDrafts(products)
assert.deepEqual(drafts.map(item => item.quantity), ['3', '2', '4'])
assert.ok(drafts.every(item => item.price === ''))
const fields = render(React.createElement(ReviewItems, { items: drafts, update() {}, remove() {} }))
assert.equal((fields.match(/class="review-item"/g) || []).length, 3)
assert.equal((fields.match(/Price per item/g) || []).length, 3)
assert.equal((fields.match(/Remove item/g) || []).length, 3)
assert.ok(fields.includes('Sandwiches') && fields.includes('Pastries'))
checks++

// C/D: no food cannot publish; unknown counts remain blank and require correction.
assert.deepEqual(detectionDrafts([]), [])
assert.throws(() => confirmedItems([]), /Add between/)
const uncertain = detectionDrafts([detect('Obscured pastry', null)])
assert.equal(uncertain[0].quantity, '')
assert.throws(() => confirmedItems([{ ...uncertain[0], price: '1.50' }]), /whole quantity/)
const uncertainFields = render(React.createElement(ReviewItems, { items: uncertain, update() {}, remove() {} }))
assert.ok(uncertainFields.includes('AI couldn’t reliably count'))
assert.ok(uncertainFields.includes('Enter actual quantity'))
assert.equal(confirmedItems([{ ...uncertain[0], quantity: '6', price: '1.50' }])[0].quantity_available, 6)
checks++

// E/F: removed predictions stay removed; corrected and manually added products
// become independent listing payloads, each retaining its quantity/category/price.
const corrected = drafts.filter(item => item.name !== 'Muffin').map((item, index) => ({ ...item, quantity: index === 0 ? '8' : item.quantity, price: index === 0 ? '3.50' : '1.50' }))
corrected.push({ ...emptyItem(3), name: 'Missed salad', category: 'Prepared meals', quantity: '2', price: '4.00' })
const confirmed = confirmedItems(corrected)
assert.deepEqual(confirmed.map(item => item.name), ['Sandwich', 'Croissant', 'Missed salad'])
assert.deepEqual(confirmed.map(item => item.quantity_available), [8, 4, 2])
assert.deepEqual(confirmed.map(item => item.price_cents), [350, 150, 400])
assert.equal(confirmed[2].category, 'Prepared meals')
assert.ok(confirmed.every(item => !('quantityEstimate' in item)))
const four = confirmedItems([...corrected, { ...emptyItem(4), name: 'Cookie', quantity: '3', price: '1.00' }])
assert.equal(four.length, 4)
checks++

// One in-flight classification request per stored image, including StrictMode
// remounts; this sends no file body and never calls the upload endpoint.
let resolveClassification
let classificationCalls = 0
globalThis.fetch = async (url, options) => {
  classificationCalls++
  assert.equal(url, 'http://cafe.test/api/photos/shared-photo/classify')
  assert.equal(options.method, 'POST')
  assert.equal(options.body, undefined)
  return new Promise(resolve => { resolveClassification = resolve })
}
const firstClassification = api.classifyPhoto('shared-photo')
const secondClassification = api.classifyPhoto('shared-photo')
assert.equal(firstClassification, secondClassification)
resolveClassification(new Response(JSON.stringify({ items: products })))
assert.deepEqual(await firstClassification, { items: products })
assert.deepEqual(await secondClassification, { items: products })
assert.equal(classificationCalls, 1)
checks++

// Explicit retry after a failure remains possible. Manual publishing is the
// same existing endpoint and is independent of classification's availability.
globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'AI classification is not configured. You can add food manually.' }), { status: 503 })
await assert.rejects(api.classifyPhoto('manual-photo'), /add food manually/)
globalThis.fetch = async () => new Response(JSON.stringify({ items: [] }))
assert.deepEqual(await api.classifyPhoto('manual-photo'), { items: [] })
checks++
const OrderCard = require(`${output}/components/OrderCard.js`).default
const order = {
  id: 'order-id', listing_id: 'food-id', product_name: 'Muffin', photo_id: null,
  cafe_name: 'Campus Café', collection_location: 'UCD counter', quantity: 2,
  total_price_cents: 210, currency: 'eur', status: 'pending_payment',
  collection_code: 'NEVERSHOWBEFOREPAID', created_at: '2026-10-10T10:00:00Z',
  paid_at: null, collected_at: null, reservation_expires_at: '2026-10-10T10:31:00Z', checkout_url: null,
}
const pendingOrder = render(React.createElement(OrderCard, { order }))
assert.ok(pendingOrder.includes('Confirming payment') && pendingOrder.includes('Waiting for verified payment'))
assert.ok(!pendingOrder.includes('NEVERSHOWBEFOREPAID') && !pendingOrder.includes('Collection code'))
const paidOrder = render(React.createElement(OrderCard, { order: { ...order, status: 'ready_for_collection', collection_code: 'AB34CD67EF' } }))
assert.ok(paidOrder.includes('AB34CD67EF') && paidOrder.includes('Ready for collection'))
assert.ok(paidOrder.includes('€2.10') && paidOrder.includes('UCD counter'))
const collectedOrder = render(React.createElement(OrderCard, { order: { ...order, status: 'collected', collected_at: '2026-10-10T10:20:00Z' } }))
assert.ok(collectedOrder.includes('Collected'))
checks++

const buyDialog = render(React.createElement(OfferDialog, { listing: { ...listing, cafe_name: 'Campus Café', collection_location: 'UCD counter' }, onClose() {} }))
assert.ok(buyDialog.includes('Buy &amp; Collect') && buyDialog.includes('Quantity'))
assert.ok(buyDialog.includes('max="4"') && buyDialog.includes('UCD counter'))
assert.ok(buyDialog.includes('€1.05') && buyDialog.includes('Test payments only'))
assert.ok(render(React.createElement(ListingCard, { listing, onView() {} })).includes('Buy &amp; Collect'))
checks++

const { checkoutRequestId } = require(`${output}/utils/checkout.js`)
const requestIds = new Set(Array.from({ length: 50 }, () => checkoutRequestId()))
assert.equal(requestIds.size, 50)
assert.ok([...requestIds].every(id => /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(id)))
checks++

const paymentRequests = []
globalThis.fetch = async (url, options) => {
  paymentRequests.push({ url, options })
  if (url.endsWith('/session')) return new Response(JSON.stringify({ staff: false, cafe_name: 'Campus Café' }))
  return new Response(JSON.stringify({ order_id: 'order-id', checkout_url: 'https://checkout.stripe.com/test' }))
}
await api.createCheckout('food-id', 2, 'stable-request-id')
assert.equal(paymentRequests.length, 2)
assert.ok(paymentRequests.every(({ options }) => options.credentials === 'include'))
assert.deepEqual(JSON.parse(paymentRequests[1].options.body), { listing_id: 'food-id', quantity: 2, request_id: 'stable-request-id' })
assert.equal(paymentRequests[1].url, 'http://cafe.test/api/checkout/create-session')
checks++

paymentRequests.length = 0
await Promise.all([api.getOrders(), api.getOrder('order-id')])
assert.equal(paymentRequests.filter(({ url }) => url.endsWith('/session')).length, 1)
assert.ok(paymentRequests.some(({ url }) => url.endsWith('/orders/order-id')))
await api.collectOrder('order-id', 'AB34CD67EF')
assert.deepEqual(JSON.parse(paymentRequests.at(-1).options.body), { collection_code: 'AB34CD67EF' })
assert.ok(paymentRequests.at(-1).url.endsWith('/orders/order-id/collect'))
checks++

globalThis.fetch = async url => url.endsWith('/session')
  ? new Response(JSON.stringify({ staff: false, cafe_name: 'Campus Café' }))
  : new Response(JSON.stringify({ detail: 'There is not enough stock.' }), { status: 409 })
await assert.rejects(api.createCheckout('food-id', 5, 'stable-request-id'), /not enough stock/)
checks++

// Pi batch processing uses the existing classifier, isolates per-image errors,
// and never uploads photos again or publishes unreviewed predictions.
const { processPiBatch } = require(`${output}/services/piBatch.js`)
const PiUploadsPage = require(`${output}/pages/PiUploadsPage.js`).default
assert.ok(capture.includes('Receive from Raspberry Pi') && capture.includes('href="/staff/capture/pi"'))
assert.ok(dashboard.includes('href="/staff/capture/pi"'))
const inboxMarkup = render(React.createElement(PiUploadsPage))
assert.ok(inboxMarkup.includes('Pi uploads') && inboxMarkup.includes('Loading Pi photos'))
const manualReview = render(React.createElement(PublishReview, { photo: { id: 'pi-id' }, manual: true, onBusyChange() {}, onReset() {} }))
assert.ok(manualReview.includes('Food name') && !manualReview.includes('Checking the entire photo'))
checks++

const piRequests = []
let active = 0
globalThis.fetch = async (url, options) => {
  piRequests.push({ url, options })
  assert.equal(++active, 1, 'Pi images must be classified sequentially')
  await new Promise(resolve => setTimeout(resolve, 5))
  active--
  if (url.includes('/failed/')) return new Response(JSON.stringify({ detail: 'OpenRouter unavailable' }), { status: 502 })
  return new Response(JSON.stringify({ items: url.includes('/empty/') ? [] : [detect('Croissant', 5)] }))
}
const outcomes = []
await processPiBatch(['first', 'failed', 'empty', 'first'], result => outcomes.push(result), () => false)
assert.deepEqual(outcomes.map(outcome => outcome.photoId), ['first', 'failed', 'empty'])
assert.equal(outcomes[0].result.items[0].quantity_estimate, 5)
assert.equal(outcomes[1].error, 'OpenRouter unavailable')
assert.deepEqual(outcomes[2].result.items, [])
assert.deepEqual(piRequests.map(request => request.url), ['first', 'failed', 'empty'].map(id => `http://cafe.test/api/photos/${id}/classify`))
assert.ok(piRequests.every(({ options }) => options.method === 'POST' && !options.body && options.credentials === 'include'))
checks++

piRequests.length = 0
let stopBatch = false
await processPiBatch(['stop-first', 'never-start'], () => { stopBatch = true }, () => stopBatch)
assert.equal(piRequests.length, 1)
assert.ok(piRequests[0].url.includes('/stop-first/'))
await processPiBatch(['also-never-start'], () => assert.fail('Stopped batch produced a result'), () => true)
assert.equal(piRequests.length, 1)
checks++

piRequests.length = 0
await api.getPiInbox()
await api.dismissPiPhoto('photo-id')
assert.deepEqual(piRequests.map(request => request.url), ['http://cafe.test/api/pi/photos', 'http://cafe.test/api/pi/photos/photo-id/dismiss'])
assert.equal(piRequests[1].options.method, 'POST')
assert.ok(piRequests.every(({ options }) => !options.headers.has('Authorization')), 'The device token must never be used by the frontend')
checks++

// Source-backed Dublin averages fill each original detection independently.
const research = {
  photo_id: 'photo-id', currency: 'eur', location: 'Dublin', researched_at: '2026-10-10T10:00:00Z',
  items: products.map((product, item_index) => ({ item_index, name: product.name,
    average_price_cents: item_index === 1 ? null : item_index === 0 ? 650 : 376,
    note: item_index === 1 ? 'Not enough comparable Dublin menu prices were found. Enter a price manually.' : 'Sample average from 2 Dublin café menus.',
    samples: item_index === 1 ? [] : [{ cafe_name: 'Demo Café', product_name: product.name, price_cents: 350, url: 'https://demo.example.ie/menu', evidence_quote: `${product.name} €3.50` }],
  })),
}
const pricedDrafts = applyPriceSuggestions(detectionDrafts(products), research)
assert.deepEqual(pricedDrafts.map(item => item.price), ['6.50', '', '3.76'])
assert.equal(pricedDrafts[0].researchedPrice.samples[0].url, 'https://demo.example.ie/menu')
const priceMarkup = render(React.createElement(ReviewItems, { items: pricedDrafts, update() {}, remove() {} }))
assert.ok(priceMarkup.includes('Dublin sample average: €6.50 per item'))
assert.ok(priceMarkup.includes('href="https://demo.example.ie/menu"') && priceMarkup.includes('Menu sources'))
assert.ok(priceMarkup.includes('Enter a price manually') && priceMarkup.includes('Researched'))
assert.throws(() => confirmedItems(pricedDrafts), /euro price/)
checks++

// Late responses respect edits, deliberate clearing, removed detections, and
// newly added products. A name/category/description correction invalidates
// research for the original identity, while quantity corrections retain it.
const inProgressEdits = detectionDrafts(products).filter(item => item.key !== 1)
inProgressEdits[0] = editDraft(inProgressEdits[0], 'price', '2.50')
inProgressEdits[1] = editDraft(inProgressEdits[1], 'quantity', '8')
inProgressEdits.push({ ...emptyItem(3), name: 'Missed salad' })
const latePrices = applyPriceSuggestions(inProgressEdits, research)
assert.deepEqual(latePrices.map(item => item.price), ['2.50', '3.76', ''])
assert.equal(latePrices[1].quantity, '8')
assert.equal(latePrices.length, 3)
const cleared = editDraft(pricedDrafts[0], 'price', '')
assert.equal(applyPriceSuggestions([cleared], research)[0].price, '')
for (const field of ['name', 'description', 'category']) {
  const changed = editDraft(pricedDrafts[0], field, 'Corrected product detail')
  assert.equal(changed.price, '')
  assert.equal(changed.researchedPrice, undefined)
  assert.equal(applyPriceSuggestions([changed], research)[0].price, '')
}
const staffPriced = editDraft(pricedDrafts[0], 'price', '1.75')
assert.equal(editDraft(staffPriced, 'name', 'Staff correction').price, '1.75')
const toPublish = confirmedItems([staffPriced])[0]
assert.equal(toPublish.price_cents, 175)
assert.deepEqual(Object.keys(toPublish).sort(), ['category', 'currency', 'description', 'name', 'price_cents', 'quantity_available'])
checks++

let resolvePrices
let researchCalls = 0
globalThis.fetch = (url, options) => {
  researchCalls++
  assert.equal(url, 'http://cafe.test/api/photos/researched-photo/prices')
  assert.equal(options.method, 'POST')
  assert.equal(options.body, undefined)
  assert.equal(options.credentials, 'include')
  return new Promise(resolve => { resolvePrices = resolve })
}
const firstPrices = api.researchPrices('researched-photo')
const secondPrices = api.researchPrices('researched-photo')
assert.equal(firstPrices, secondPrices)
resolvePrices(new Response(JSON.stringify(research)))
assert.deepEqual(await firstPrices, research)
assert.deepEqual(await secondPrices, research)
assert.equal(researchCalls, 1)
globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Research is unavailable. Enter prices manually.' }), { status: 503 })
await assert.rejects(api.researchPrices('retry-prices'), /Enter prices manually/)
globalThis.fetch = async () => new Response(JSON.stringify(research))
assert.deepEqual(await api.researchPrices('retry-prices'), research)
checks++

console.log(`${checks} staff/payment/Pi/pricing workflow checks passed (mocked HTTP and React server rendering; no browser interaction).`)
