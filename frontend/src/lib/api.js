const DEFAULT_API_BASE = '/api/v1'
const DEFAULT_HEALTH_URL = '/health'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE).replace(/\/+$/, '')
export const HEALTH_URL = import.meta.env.VITE_HEALTH_URL || DEFAULT_HEALTH_URL

export class ApiError extends Error {
  constructor(message, { status = 0, detail = null, isNotImplemented = false } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.isNotImplemented = isNotImplemented
  }
}

let tokenGetter = () => null

export function setApiTokenGetter(fn) {
  tokenGetter = fn
}

async function request(path, { method = 'GET', body, auth = false, baseUrl = API_BASE_URL } = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }

  if (auth) {
    const token = tokenGetter?.()
    if (!token) {
      throw new ApiError('Please sign in to perform this action.', { status: 401 })
    }
    headers.Authorization = `Bearer ${token}`
  }

  let res
  try {
    res = await fetch(`${baseUrl}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (err) {
    throw new ApiError(
      `Cannot reach backend at ${baseUrl}. Make sure FastAPI is running and CORS allows ${window.location.origin}.`,
      { status: 0, detail: err?.message },
    )
  }

  if (res.status === 204) {
    return null
  }

  const contentType = res.headers.get('content-type') || ''
  const data = contentType.includes('application/json') ? await res.json().catch(() => null) : await res.text().catch(() => null)

  if (!res.ok) {
    const detail = data?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d?.msg || JSON.stringify(d)).join('; ')
          : data?.message || `Request failed with status ${res.status}`

    throw new ApiError(message, {
      status: res.status,
      detail,
      isNotImplemented: res.status === 404 || res.status === 405 || res.status === 501,
    })
  }

  return data
}

export const api = {
  // Health
  getHealth: () => request('', { baseUrl: HEALTH_URL }),

  // Catalogue (Public)
  listGates: (collegeId) => {
    const qs = collegeId ? `?college_id=${encodeURIComponent(collegeId)}` : ''
    return request(`/gates${qs}`)
  },
  listRestaurants: () => request('/restaurants'),
  listMenuItems: (restaurantId) => request(`/restaurants/${encodeURIComponent(restaurantId)}/menu`),

  // Students (Auth)
  getMyProfile: () => request('/students/me', { auth: true }),
  upsertMyProfile: (payload) => request('/students/me', { method: 'PUT', body: payload, auth: true }),

  // Shared Cart Groups (Auth)
  listGroups: () => request('/groups', { auth: true }),
  createGroup: (payload) => request('/groups', { method: 'POST', body: payload, auth: true }),
  getGroup: (groupId) => request(`/groups/${encodeURIComponent(groupId)}`, { auth: true }),
  joinGroup: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/join`, { method: 'POST', auth: true }),
  getGroupSummary: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/summary`, { auth: true }),
  checkoutGroup: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/checkout`, { method: 'POST', auth: true }),
  getGroupDelivery: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/delivery`, { auth: true }),
  getGroupCharges: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/charges`, { auth: true }),

  // Shared Cart Items (Auth)
  listCartItems: (groupOrderId) => request(`/cart/${encodeURIComponent(groupOrderId)}`, { auth: true }),
  addCartItem: (payload) => request('/cart/items', { method: 'POST', body: payload, auth: true }),
  updateCartItem: (itemId, quantity) =>
    request(`/cart/items/${encodeURIComponent(itemId)}`, { method: 'PATCH', body: { quantity }, auth: true }),
  deleteCartItem: (itemId) =>
    request(`/cart/items/${encodeURIComponent(itemId)}`, { method: 'DELETE', auth: true }),

  // AI Recommendations — Chat to Cart (Auth)
  getRecommendations: (payload) =>
    request('/recommendations', { method: 'POST', body: payload, auth: true }),

  // Notifications (Auth)
  listNotifications: () => request('/notifications', { auth: true }),
  markNotificationRead: (notificationId) =>
    request(`/notifications/${encodeURIComponent(notificationId)}/read`, { method: 'PATCH', auth: true }),

  // Deliveries & Parcels (Auth)
  getDelivery: (deliveryId) => request(`/deliveries/${encodeURIComponent(deliveryId)}`, { auth: true }),
  getDeliveryHistory: (deliveryId) => request(`/deliveries/${encodeURIComponent(deliveryId)}/history`, { auth: true }),
  getDeliveryLocation: (deliveryId) => request(`/deliveries/${encodeURIComponent(deliveryId)}/location`, { auth: true }),
  listDeliveryParcels: (deliveryId) => request(`/deliveries/${encodeURIComponent(deliveryId)}/parcels`, { auth: true }),
  verifyParcel: (deliveryId, parcelId, code) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/parcels/${encodeURIComponent(parcelId)}/verify`, {
      method: 'POST',
      body: { code },
      auth: true,
    }),
  regenerateParcelCode: (deliveryId, parcelId) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/parcels/${encodeURIComponent(parcelId)}/regenerate-code`, {
      method: 'POST',
      auth: true,
    }),
  assignDelivery: (deliveryId, payload) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/assign`, { method: 'POST', body: payload, auth: true }),
  acceptDelivery: (deliveryId) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/accept`, { method: 'POST', auth: true }),
  rejectDelivery: (deliveryId, notes) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/reject`, {
      method: 'POST',
      body: notes ? { notes } : {},
      auth: true,
    }),
  updateDeliveryStatus: (deliveryId, payload) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/status`, { method: 'PATCH', body: payload, auth: true }),
  recordDeliveryLocation: (deliveryId, payload) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/location`, {
      method: 'POST',
      body: payload,
      auth: true,
    }),
  calculateDeliveryCharges: (deliveryId, payload) =>
    request(`/deliveries/${encodeURIComponent(deliveryId)}/charges/calculate`, {
      method: 'POST',
      body: payload,
      auth: true,
    }),

  // Delivery Persons
  createDeliveryPerson: (payload) =>
    request('/delivery-persons', { method: 'POST', body: payload, auth: true }),
  listDeliveryPersons: () => request('/delivery-persons', { auth: true }),
  getMyDeliveries: () => request('/delivery-persons/me/deliveries', { auth: true }),
  updateMyAvailability: (is_available) =>
    request('/delivery-persons/me/availability', { method: 'PATCH', body: { is_available }, auth: true }),

  // Campus Bids (calls backend route directly; backend must implement /api/v1/bids)
  listBids: () => request('/bids', { auth: true }),
  createBidRequest: (payload) => request('/bids', { method: 'POST', body: payload, auth: true }),
  joinBidPool: (bidId, payload) => request(`/bids/${encodeURIComponent(bidId)}/join`, { method: 'POST', body: payload, auth: true }),
  commitBidOffer: (bidId, offerId) =>
    request(`/bids/${encodeURIComponent(bidId)}/offers/${encodeURIComponent(offerId)}/commit`, { method: 'POST', auth: true }),
  cancelBidCommitment: (bidId) =>
    request(`/bids/${encodeURIComponent(bidId)}/cancel`, { method: 'POST', auth: true }),

  // Shared Cart Payment Window / Penalty / Cancel-Share (calls backend routes directly)
  payGroupShare: (groupId) => request(`/groups/${encodeURIComponent(groupId)}/pay`, { method: 'POST', auth: true }),
  cancelGroupShare: (groupId) =>
    request(`/groups/${encodeURIComponent(groupId)}/cancel-share`, { method: 'POST', auth: true }),
  getMyPenalties: () => request('/students/me/penalties', { auth: true }),
}
