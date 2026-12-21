import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, Bell, Check, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

export function NotificationsPage() {
  const { isAuthenticated, setAuthDialogOpen, notifications, refreshNotifications } = useAuth()
  const [refreshing, setRefreshing] = useState(false)
  const [busyId, setBusyId] = useState('')

  const handleRefresh = async () => {
    setRefreshing(true)
    await refreshNotifications()
    setRefreshing(false)
  }

  const handleMarkRead = async (id) => {
    setBusyId(id)
    try {
      await api.markNotificationRead(id)
      await refreshNotifications()
      toast.success('Marked as read')
    } catch (err) {
      toast.error(err?.message || 'Failed to update notification')
    } finally {
      setBusyId('')
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Bell className="size-6 text-primary" />
            <h1 className="text-3xl font-extrabold tracking-tight">Notifications</h1>
          </div>
          <p className="text-sm text-muted-foreground">
            Parcel collection OTPs, order checkouts, and delivery status updates from <code>GET /api/v1/notifications</code>.
          </p>
        </div>
        <Button variant="outline" size="icon" onClick={handleRefresh} aria-label="Refresh notifications">
          <RefreshCw className={`size-4 ${refreshing ? 'animate-spin' : ''}`} />
        </Button>
      </div>

      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in required</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span>Sign in to view your notifications and parcel OTP codes.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : notifications.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Bell className="mb-3 size-10 text-muted-foreground/50" />
            <p className="font-semibold">All caught up</p>
            <p className="mt-1 text-sm text-muted-foreground">
              No notifications yet. Join a Shared Cart to receive real-time updates and OTPs here.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => (
            <Card key={n.id} className={n.is_read ? 'opacity-75' : 'border-primary/40'}>
              <CardHeader className="pb-2">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base font-bold">
                      {n.title}
                      {!n.is_read ? <Badge className="text-[10px]">New</Badge> : null}
                    </CardTitle>
                    <CardDescription className="text-xs">
                      {formatDateTime(n.created_at)} • {n.type}
                    </CardDescription>
                  </div>
                  {!n.is_read ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === n.id}
                      onClick={() => handleMarkRead(n.id)}
                    >
                      <Check className="size-3.5" /> Read
                    </Button>
                  ) : null}
                </div>
              </CardHeader>
              <CardContent className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm">{n.message}</p>
                <div className="flex shrink-0 gap-2">
                  {n.group_order_id ? (
                    <Button size="sm" variant="ghost" asChild>
                      <Link to={`/shared-cart/${encodeURIComponent(n.group_order_id)}`}>
                        Open Cart
                      </Link>
                    </Button>
                  ) : null}
                  {n.delivery_id ? (
                    <Button size="sm" variant="ghost" asChild>
                      <Link to={`/deliveries/${encodeURIComponent(n.delivery_id)}`}>
                        Track
                      </Link>
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
