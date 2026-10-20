import React from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Mic, Clock, Moon, Sun, Zap } from 'lucide-react'
import { useTheme } from '../contexts/ThemeContext'
import styles from './Navbar.module.css'

export function Navbar() {
  const { theme, toggle } = useTheme()
  const { pathname } = useLocation()

  return (
    <nav className={styles.nav}>
      <div className={styles.inner}>
        {/* Logo */}
        <Link to="/" className={styles.logo}>
          <span className={styles.logoIcon}>
            <Zap size={18} strokeWidth={2.5} />
          </span>
          <span className={styles.logoText}>VoiceCloser</span>
        </Link>

        {/* Tabs */}
        <div className={styles.tabs}>
          <Link
            to="/"
            className={`${styles.tab} ${pathname === '/' ? styles.tabActive : ''}`}
          >
            <Mic size={15} />
            Live Call
          </Link>
          <Link
            to="/history"
            className={`${styles.tab} ${pathname === '/history' ? styles.tabActive : ''}`}
          >
            <Clock size={15} />
            Call History
          </Link>
        </div>

        {/* Theme toggle */}
        <button
          id="theme-toggle"
          onClick={toggle}
          className={styles.themeBtn}
          aria-label="Toggle theme"
          title={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
        >
          {theme === 'light' ? <Moon size={18} /> : <Sun size={18} />}
        </button>
      </div>
    </nav>
  )
}
