import type { ReactNode } from 'react'

const paths = {
  plus: <path d="M12 4v16M4 12h16" />,
  upload: <path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6" />,
  store: <><path d="M3 9 5 3h14l2 6M4 12v9h16v-9M9 21v-7h6v7" /><path d="M3 9v2a3 3 0 0 0 5 2 3 3 0 0 0 4 0 3 3 0 0 0 4 0 3 3 0 0 0 5-2V9H3Z" /></>,
  leaf: <><path d="M20 4c-7-1-13 1-14 7-1 4 2 7 6 6 6-1 8-7 8-13Z" /><path d="M4 21 15 10M9 16l-1-5m5 1 4 1" /></>,
  pin: <><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
  arrow: <path d="M4 12h15m-5-5 5 5-5 5" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  grid: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
  bag: <><path d="M5 7h14l1 14H4L5 7Z" /><path d="M9 9V5a3 3 0 0 1 6 0v4" /></>,
  camera: <><path d="m8 5 1-2h6l1 2h4a1 1 0 0 1 1 1v14H3V6a1 1 0 0 1 1-1h4Z" /><circle cx="12" cy="12" r="4" /><path d="M17.5 8h.01" /></>,
  sparkles: <path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Zm7-1v4m-2-2h4M3 18v4m-2-2h4" />,
  user: <><circle cx="12" cy="7" r="3.5" /><path d="M5 21v-3a7 7 0 0 1 14 0v3H5Z" /></>,
  check: <path d="m6 12 4 4 8-9" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6m0-10h.01" /></>,
  refresh: <path d="M20 8a8 8 0 0 0-14-3L3 8m0-5v5h5M4 16a8 8 0 0 0 14 3l3-3m0 5v-5h-5" />,
  utensils: <path d="M5 3v7m-3-7v5a3 3 0 0 0 6 0V3M5 11v10M18 3c-3 3-4 6-4 10h5V3h-1Zm1 10v8" />,
  flame: <path d="M13 3c1 5 6 6 6 12a7 7 0 0 1-14 0c0-3 2-5 4-7 0 3 2 4 2 4s3-4 2-9Z" />,
  image: <><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8" cy="8" r="1.5" /><path d="m3 17 5-5 4 4 4-6 5 7" /></>,
} satisfies Record<string, ReactNode>

export type IconName = keyof typeof paths

export default function Icon({ name, className = '' }: { name: IconName; className?: string }) {
  return (
    <svg className={`icon ${className}`} width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {paths[name]}
    </svg>
  )
}
