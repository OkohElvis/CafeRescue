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
for (const file of ['components/Icon.tsx', 'components/PublishReview.tsx', 'components/StockRow.tsx', 'components/ListingCard.tsx', 'components/OfferDialog.tsx', 'components/Layout.tsx', 'pages/DashboardPage.tsx', 'pages/CapturePage.tsx', 'services/api.ts', 'utils/listings.ts']) {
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
const { default: PublishReview, priceInCents } = require(`${output}/components/PublishReview.js`)
const ListingCard = require(`${output}/components/ListingCard.js`).default
const OfferDialog = require(`${output}/components/OfferDialog.js`).default
const DashboardPage = require(`${output}/pages/DashboardPage.js`).default
const CapturePage = require(`${output}/pages/CapturePage.js`).default
const render = component => renderToStaticMarkup(React.createElement(MemoryRouter, null, component))
let checks = 0

for (const [value, cents] of [['0', 0], ['0.01', 1], ['1.05', 105], ['1.5', 150], ['2.90', 290], ['10000', 1000000]]) assert.equal(priceInCents(value), cents)
for (const value of ['-1', '1.999', '1e2', '1,50', '', 'NaN', '10000.01']) assert.equal(priceInCents(value), null)
checks++

const payload = { photo_id: 'photo-id', items: [{ name: 'Muffin', description: '', quantity_available: 4, price_cents: 105, currency: 'eur' }] }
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
assert.ok(review.includes('Price per item (€)') && review.includes('Publish 1 offer'))
checks++

const dashboard = render(React.createElement(DashboardPage))
assert.ok(dashboard.includes('href="/capture"') && dashboard.includes('On the student app'))
assert.ok(dashboard.includes('Loading your café’s offers'))
assert.ok(!dashboard.includes('Pi-Cam Online') && !dashboard.includes('96.4%'))
checks++
console.log(`${checks} staff workflow checks passed (mocked HTTP and React server rendering; no browser interaction).`)
