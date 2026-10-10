import { useEffect } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import Icon from './Icon'
import type { IconName } from './Icon'

type Audience = 'consumer' | 'staff'
const navigation: Record<Audience, { to: string; label: string; icon: IconName }[]> = {
  consumer: [
    { to: '/', label: 'Offers', icon: 'bag' },
    { to: '/orders', label: 'My Orders', icon: 'user' },
    { to: '/#how-it-works', label: 'Guide', icon: 'info' },
  ],
  staff: [
    { to: '/staff', label: 'Dashboard', icon: 'grid' },
    { to: '/staff/capture', label: 'Scan', icon: 'camera' },
    { to: '/staff/collections', label: 'Collections', icon: 'bag' },
  ],
}

export default function Layout({ audience }: { audience: Audience }) {
  const location = useLocation()
  const staff = audience === 'staff'
  const links = navigation[audience]
  const home = staff ? '/staff' : '/'
  const marketplace = !staff && location.pathname === '/'
  const path = location.pathname.replace(/\/+$/, '') || '/'
  const activeLink = links.find(({ to }) => to.includes('#')
    ? `${path}${location.hash}` === to
    : !(marketplace && location.hash) && (path === to || (to === '/orders' && path.startsWith('/orders/')) || (to === '/staff/capture' && path.startsWith('/staff/capture/'))))
  const pageName = activeLink?.label || (staff ? 'Staff' : 'Offers')

  useEffect(() => {
    if (location.hash) {
      const frame = requestAnimationFrame(() => {
        document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'smooth' })
      })
      return () => cancelAnimationFrame(frame)
    }
  }, [location.pathname, location.hash])

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">Skip to content</a>
      <header className="site-header">
        <div className="header-inner">
          <Link to={home} className="brand" aria-label={staff ? 'Café Rescue staff home' : 'Café Rescue home'}>
            <span className="brand-mark"><Icon name="leaf" /></span>
            <span>
              <span className="brand-title">Café Rescue <span className="page-breadcrumb">/ {pageName}</span></span>
              <span className="brand-subtitle">UCD Belfield · Campus Hub</span>
            </span>
          </Link>
          <div className="header-actions">
            <span className="campus-badge"><span className="status-dot" /> {staff ? 'Staff workspace' : 'Campus pickup'}</span>
            <Link to={staff ? '/staff' : '/orders'} className="profile-link" aria-label={staff ? 'Open café dashboard' : 'Open my orders'}><Icon name="user" /></Link>
          </div>
        </div>
      </header>
      <main id="main-content" className={marketplace ? 'marketplace-main' : staff && path === '/staff' ? 'staff-main' : 'workspace-main'}>
        <Outlet />
      </main>
      <nav className="bottom-navigation" aria-label={staff ? 'Employee navigation' : 'Consumer navigation'}>
        {links.map(({ to, label, icon }) => {
          const active = activeLink?.to === to
          return (
            <Link
              key={to}
              to={to}
              aria-current={active ? (to.includes('#') ? 'location' : 'page') : undefined}
              aria-label={label === 'Scan' ? 'Scan or upload a food photo' : label}
              className={`bottom-nav-link ${icon === 'camera' ? 'scan-nav-link' : ''} ${active ? 'is-active' : ''}`}
            >
              <span className="nav-icon"><Icon name={icon} /></span>
              <span>{label}</span>
            </Link>
          )
        })}
      </nav>
    </div>
  )
}
