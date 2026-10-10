interface PlaceholderPageProps {
  title: string
  description: string
}

export default function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <section>
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="mt-3 text-slate-600">{description}</p>
      <p className="mt-6 rounded-lg border border-slate-200 bg-white p-5">
        Coming soon.
      </p>
    </section>
  )
}
