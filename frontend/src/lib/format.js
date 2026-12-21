export function formatINR(amount) {
  const num = Number(amount ?? 0)
  if (Number.isNaN(num)) return '₹0.00'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(num)
}

export function formatShortId(id) {
  if (!id) return ''
  const str = String(id)
  if (str.length <= 12) return str
  return `${str.slice(0, 6)}…${str.slice(-4)}`
}

export function formatRelativeDeadline(iso) {
  if (!iso) return ''
  const target = new Date(iso).getTime()
  const now = Date.now()
  const diffMs = target - now
  if (Number.isNaN(target)) return ''
  if (diffMs <= 0) return 'Deadline passed'
  const totalSec = Math.floor(diffMs / 1000)
  const hrs = Math.floor(totalSec / 3600)
  const mins = Math.floor((totalSec % 3600) / 60)
  const secs = totalSec % 60
  if (hrs >= 24) {
    const days = Math.floor(hrs / 24)
    return `${days}d ${hrs % 24}h left`
  }
  if (hrs > 0) return `${hrs}h ${mins}m left`
  return `${mins}m ${String(secs).padStart(2, '0')}s left`
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function toLocalDateTimeInput(minutesFromNow = 45) {
  const d = new Date(Date.now() + minutesFromNow * 60 * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function formatStatusLabel(status) {
  if (!status) return 'Unknown'
  return String(status)
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}
