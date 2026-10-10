import StaffOrders from '../components/StaffOrders'

export default function CollectionsPage() {
  return (
    <section className="orders-page">
      <h1>Collections</h1>
      <p>Check a student’s collection code before handing over their order.</p>
      <StaffOrders />
    </section>
  )
}
