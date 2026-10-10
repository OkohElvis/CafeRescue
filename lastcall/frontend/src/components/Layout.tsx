import { useEffect } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import Icon from './Icon'
import type { IconName } from './Icon'

const links: { to: string; label: string; icon: IconName }[] = [
  { to: '/dashboard', label: 'Dashboard', icon: 'grid' },
  { to: '/', label: 'Offers', icon: 'bag' },
  { to: '/capture', label: 'Scan', icon: 'camera' },
  { to: '/#how-it-works', label: 'Guide', icon: 'info' },
  { to: '/subscription', label: 'Pro', icon: 'sparkles' },
]

export default function Layout() {
  const location = useLocation()
  const marketplace = location.pathname === '/'
  const pageName = links.find((link) => link.to === location.pathname)?.label || 'Offers'

  useEffect(() => {
    if (location.hash === '#how-it-works') {
      const frame = requestAnimationFrame(() => {
        document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' })
      })
      return () => cancelAnimationFrame(frame)
    }
  }, [location.pathname, location.hash])

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">Skip to content</a>
      <header className="site-header">
        <div className="header-inner">
          <Link to="/" className="brand" aria-label="Café Rescue home">
            <span className="brand-mark"><Icon name="leaf" /></span>
            <span>
              <span className="brand-title">Café Rescue <span className="page-breadcrumb">/ {pageName}</span></span>
              <span className="brand-subtitle">UCD Belfield · Campus Hub</span>
            </span>
          </Link>
          <div className="header-actions">
            <span className="campus-badge"><span className="status-dot" /> Campus pickup</span>
            <Link to="/dashboard" className="profile-link" aria-label="Open café dashboard"><Icon name="user" /></Link>
          </div>
        </div>
      </header>
      <main id="main-content" className={marketplace ? 'marketplace-main' : location.pathname === '/dashboard' ? 'staff-main' : 'workspace-main'}>
        <Outlet />
      </main>
      <nav className="bottom-navigation" aria-label="Main navigation">
        {links.map(({ to, label, icon }) => {
          const active = to.includes('#')
            ? marketplace && location.hash === '#how-it-works'
            : location.pathname === to && !(to === '/' && location.hash)
          return (
            <Link
              key={to}
              to={to}
              aria-current={active ? (to.includes('#') ? 'location' : 'page') : undefined}
              aria-label={label === 'Scan' ? 'Scan or upload a food photo' : label}
              className={`bottom-nav-link ${to === '/capture' ? 'scan-nav-link' : ''} ${active ? 'is-active' : ''}`}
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
