import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, setApiTokenGetter } from '@/lib/api'
import { isSupabaseConfigured, supabase } from '@/lib/supabase'

const TOKEN_STORAGE_KEY = 'gatepool_access_token'

const AuthContext = createContext(null)

function decodeJwtPayload(token) {
  try {
    const [, payload] = token.split('.')
    if (!payload) return null
    const normalized = payload.replace(/-/g, '+').replace(/_/g, '/')
    const json = atob(normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), '='))
    return JSON.parse(json)
  } catch {
    return null
  }
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY) || '')
  const [supabaseUser, setSupabaseUser] = useState(null)
  const [profile, setProfile] = useState(null)
  const [profileLoading, setProfileLoading] = useState(false)
  const [authDialogOpen, setAuthDialogOpen] = useState(false)
  const [selectedGate, setSelectedGate] = useState(() => localStorage.getItem('gatepool_selected_gate') || '')
  const [notifications, setNotifications] = useState([])
  const [health, setHealth] = useState(null)

  useEffect(() => {
    setApiTokenGetter(() => token || null)
  }, [token])

  // Check backend health once on mount
  useEffect(() => {
    api
      .getHealth()
      .then((res) => setHealth({ ok: true, ...res }))
      .catch(() => setHealth({ ok: false }))
  }, [])

  // Sync Supabase auth session when configured
  useEffect(() => {
    if (!isSupabaseConfigured || !supabase) return

    supabase.auth.getSession().then(({ data }) => {
      if (data?.session) {
        setToken(data.session.access_token)
        setSupabaseUser(data.session.user)
        localStorage.setItem(TOKEN_STORAGE_KEY, data.session.access_token)
      }
    })

    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) {
        setToken(session.access_token)
        setSupabaseUser(session.user)
        localStorage.setItem(TOKEN_STORAGE_KEY, session.access_token)
      } else {
        setSupabaseUser(null)
      }
    })

    return () => listener?.subscription?.unsubscribe()
  }, [])

  const jwtClaims = useMemo(() => (token ? decodeJwtPayload(token) : null), [token])

  const user = useMemo(() => {
    if (supabaseUser) return supabaseUser
    if (!token || !jwtClaims?.sub) return null
    return {
      id: jwtClaims.sub,
      email: jwtClaims.email || '',
      role: jwtClaims.role || 'authenticated',
    }
  }, [supabaseUser, token, jwtClaims])

  const isAuthenticated = Boolean(token && user)

  const refreshProfile = useCallback(async () => {
    if (!token) {
      setProfile(null)
      return null
    }
    setProfileLoading(true)
    try {
      const data = await api.getMyProfile()
      setProfile(data)
      return data
    } catch (err) {
      if (err?.status === 404) {
        setProfile(null)
      }
      return null
    } finally {
      setProfileLoading(false)
    }
  }, [token])

  const refreshNotifications = useCallback(async () => {
    if (!token) {
      setNotifications([])
      return []
    }
    try {
      const list = await api.listNotifications()
      setNotifications(Array.isArray(list) ? list : [])
      return list
    } catch {
      return []
    }
  }, [token])

  useEffect(() => {
    if (isAuthenticated) {
      refreshProfile()
      refreshNotifications()
    } else {
      setProfile(null)
      setNotifications([])
    }
  }, [isAuthenticated, refreshProfile, refreshNotifications])

  // Subscribe to Supabase Realtime notifications when configured
  useEffect(() => {
    if (!isSupabaseConfigured || !supabase || !user?.id) return

    const channel = supabase
      .channel(`notifications:${user.id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'notifications',
          filter: `user_id=eq.${user.id}`,
        },
        () => {
          refreshNotifications()
        },
      )
      .subscribe()

    return () => {
      supabase.removeChannel(channel)
    }
  }, [user?.id, refreshNotifications])

  const signInWithToken = useCallback((rawToken) => {
    const clean = rawToken.trim().replace(/^Bearer\s+/i, '')
    setApiTokenGetter(() => clean || null)
    localStorage.setItem(TOKEN_STORAGE_KEY, clean)
    setToken(clean)
    setAuthDialogOpen(false)
  }, [])

  const signInWithEmail = useCallback(async (email, password) => {
    if (!isSupabaseConfigured || !supabase) {
      throw new Error('Supabase URL & Publishable Key are not set in frontend/.env. Use a Bearer JWT instead.')
    }
    const { data, error } = await supabase.auth.signInWithPassword({ email, password })
    if (error) throw error
    if (data?.session?.access_token) {
      setApiTokenGetter(() => data.session.access_token)
      localStorage.setItem(TOKEN_STORAGE_KEY, data.session.access_token)
      setToken(data.session.access_token)
      setSupabaseUser(data.user)
      setAuthDialogOpen(false)
    }
    return data
  }, [])

  const signUpWithEmail = useCallback(async (email, password) => {
    if (!isSupabaseConfigured || !supabase) {
      throw new Error('Supabase URL & Publishable Key are not set in frontend/.env.')
    }
    const { data, error } = await supabase.auth.signUp({ email, password })
    if (error) throw error
    if (data?.session?.access_token) {
      setApiTokenGetter(() => data.session.access_token)
      localStorage.setItem(TOKEN_STORAGE_KEY, data.session.access_token)
      setToken(data.session.access_token)
      setSupabaseUser(data.user)
      setAuthDialogOpen(false)
    }
    return data
  }, [])

  const signOut = useCallback(async () => {
    if (isSupabaseConfigured && supabase) {
      await supabase.auth.signOut().catch(() => {})
    }
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    setToken('')
    setSupabaseUser(null)
    setProfile(null)
    setNotifications([])
  }, [])

  const updateSelectedGate = useCallback((gateName) => {
    setSelectedGate(gateName)
    localStorage.setItem('gatepool_selected_gate', gateName)
  }, [])

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.is_read).length,
    [notifications],
  )

  const value = useMemo(
    () => ({
      token,
      user,
      profile,
      profileLoading,
      isAuthenticated,
      isSupabaseConfigured,
      authDialogOpen,
      setAuthDialogOpen,
      selectedGate,
      setSelectedGate: updateSelectedGate,
      notifications,
      unreadCount,
      health,
      refreshProfile,
      refreshNotifications,
      signInWithToken,
      signInWithEmail,
      signUpWithEmail,
      signOut,
    }),
    [
      token,
      user,
      profile,
      profileLoading,
      isAuthenticated,
      authDialogOpen,
      selectedGate,
      updateSelectedGate,
      notifications,
      unreadCount,
      health,
      refreshProfile,
      refreshNotifications,
      signInWithToken,
      signInWithEmail,
      signUpWithEmail,
      signOut,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
