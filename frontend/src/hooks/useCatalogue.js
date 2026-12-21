import { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'

export function useCatalogue(collegeId = '') {
  const [restaurants, setRestaurants] = useState([])
  const [gates, setGates] = useState([])
  const [menuCache, setMenuCache] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [restList, gateList] = await Promise.all([
        api.listRestaurants(),
        api.listGates(collegeId || undefined),
      ])
      setRestaurants(Array.isArray(restList) ? restList : [])
      setGates(Array.isArray(gateList) ? gateList : [])
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }, [collegeId])

  useEffect(() => {
    refresh()
  }, [refresh])

  const loadMenu = useCallback(
    async (restaurantId, { force = false } = {}) => {
      if (!restaurantId) return []
      if (!force && menuCache[restaurantId]) return menuCache[restaurantId]
      const items = await api.listMenuItems(restaurantId)
      const list = Array.isArray(items) ? items : []
      setMenuCache((prev) => ({ ...prev, [restaurantId]: list }))
      return list
    },
    [menuCache],
  )

  return {
    restaurants,
    gates,
    menuCache,
    loading,
    error,
    refresh,
    loadMenu,
  }
}
