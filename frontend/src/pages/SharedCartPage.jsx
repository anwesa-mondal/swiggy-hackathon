import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  Clock,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Users,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import {
  formatDateTime,
  formatINR,
  formatRelativeDeadline,
  formatShortId,
  toLocalDateTimeInput,
} from '@/lib/format'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'

export function SharedCartPage({ catalogue }) {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { user, isAuthenticated, setAuthDialogOpen, selectedGate } = useAuth()
  const { restaurants, gates } = catalogue

  const [groups, setGroups] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [joiningId, setJoiningId] = useState('')
  const [lookupId, setLookupId] = useState('')
  const [tick, setTick] = useState(0)

  // Create group dialog
  const [createOpen, setCreateOpen] = useState(Boolean(searchParams.get('restaurant')))
  const [restaurantId, setRestaurantId] = useState(searchParams.get('restaurant') || '')
  const [deliveryGate, setDeliveryGate] = useState(selectedGate || '')
  const [deadline, setDeadline] = useState(toLocalDateTimeInput(45))
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => {
    if (selectedGate && !deliveryGate) setDeliveryGate(selectedGate)
  }, [selectedGate, deliveryGate])

  useEffect(() => {
    if (!restaurantId && restaurants.length > 0) {
      setRestaurantId(restaurants[0].id)
    }
  }, [restaurants, restaurantId])

  const restaurantMap = useMemo(() => {
    const m = {}
    for (const r of restaurants) m[r.id] = r
    return m
  }, [restaurants])

  const loadGroups = useCallback(async () => {
    if (!isAuthenticated) {
      setGroups([])
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const list = await api.listGroups()
      setGroups(Array.isArray(list) ? list : [])
    } catch (err) {
      setError(err)
      setGroups([])
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadGroups()
  }, [loadGroups])

  const handleCreateGroup = async (e) => {
    e.preventDefault()
    if (!isAuthenticated) {
      setAuthDialogOpen(true)
      return
    }
    if (!restaurantId || !deliveryGate || !deadline) {
      toast.error('Please fill all fields')
      return
    }
    setCreating(true)
    try {
      const created = await api.createGroup({
        restaurant_id: restaurantId,
        delivery_gate: deliveryGate,
        deadline: new Date(deadline).toISOString(),
      })
      toast.success('Shared Cart created!')
      setCreateOpen(false)
      navigate(`/shared-cart/${encodeURIComponent(created.id)}`)
    } catch (err) {
      toast.error(err?.message || 'Could not create shared cart')
    } finally {
      setCreating(false)
    }
  }

  const handleJoinAndOpen = async (groupId) => {
    setJoiningId(groupId)
    try {
      await api.joinGroup(groupId)
      toast.success('Joined Shared Cart')
      navigate(`/shared-cart/${encodeURIComponent(groupId)}`)
    } catch (err) {
      toast.error(err?.message || 'Could not join group')
    } finally {
      setJoiningId('')
    }
  }

  const handleLookup = (e) => {
    e.preventDefault()
    const clean = lookupId.trim()
    if (!clean) return
    navigate(`/shared-cart/${encodeURIComponent(clean)}`)
  }

  return (
    <div className="space-y-6" data-tick={tick}>
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Users className="size-6 text-primary" />
            <h1 className="text-3xl font-extrabold tracking-tight">Shared Cart</h1>
            <Badge variant="outline" className="border-success/40 bg-success/10 text-success">
              Live • /groups
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            An admin starts a cart with a time quantum, students from the same college join and add items, and delivery fees split automatically when it closes.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon" onClick={loadGroups} aria-label="Refresh groups">
            <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogTrigger asChild>
              <Button className="font-semibold">
                <Plus className="size-4" /> Start Shared Cart
              </Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-md">
              <DialogHeader>
                <DialogTitle>Start a Shared Cart</DialogTitle>
                <DialogDescription>
                  You become the cart admin and can close &amp; check out the group once minimum order is met or the timer ends.
                </DialogDescription>
              </DialogHeader>
              <form onSubmit={handleCreateGroup} className="space-y-4">
                <div className="space-y-1.5">
                  <Label>Restaurant</Label>
                  <Select value={restaurantId} onValueChange={setRestaurantId} required>
                    <SelectTrigger className="w-full">
                      <SelectValue placeholder="Choose restaurant" />
                    </SelectTrigger>
                    <SelectContent>
                      {restaurants.map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.name} (Min {formatINR(r.minimum_order)})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <Label>Campus Delivery Gate</Label>
                  <Select value={deliveryGate} onValueChange={setDeliveryGate} required>
                    <SelectTrigger className="w-full">
                      <SelectValue placeholder="Select gate" />
                    </SelectTrigger>
                    <SelectContent>
                      {gates.map((g) => (
                        <SelectItem key={g.id} value={g.gate_name}>
                          {g.gate_name} ({g.college_id})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="group-deadline">Cart Time Quantum (Deadline)</Label>
                  <Input
                    id="group-deadline"
                    type="datetime-local"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    required
                  />
                </div>

                <DialogFooter>
                  <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={creating}>
                    {creating ? 'Creating…' : 'Create Shared Cart'}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Policy Accordion */}
      <Accordion type="single" collapsible className="rounded-xl border bg-card px-4">
        <AccordionItem value="rules" className="border-b-0">
          <AccordionTrigger className="text-sm font-bold hover:no-underline">
            <span className="flex items-center gap-2">
              <ShieldAlert className="size-4 text-primary" />
              Delivery Split, Payment Window &amp; Backoff Penalty Rules
            </span>
          </AccordionTrigger>
          <AccordionContent className="grid gap-3 pb-4 text-sm text-muted-foreground sm:grid-cols-3">
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Delivery Charge Split</p>
              <p className="mt-1">At checkout, delivery fees are allocated accurately in paise across participants (equal or proportional).</p>
            </div>
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Cancel Without Penalty</p>
              <p className="mt-1">Partners may cancel their order share before paying by paying only their split of the delivery charge.</p>
            </div>
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Non-Payment Window Expiry</p>
              <p className="mt-1">If the payment window expires, the platform covers the order upfront and adds a backoff penalty to the defaulter&apos;s next order.</p>
            </div>
          </AccordionContent>
        </AccordionItem>
      </Accordion>

      {/* Open by Group ID */}
      <form onSubmit={handleLookup} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            placeholder="Open any Shared Cart (open or closed) by Group Order ID…"
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
            className="pl-9"
          />
        </div>
        <Button type="submit" variant="outline" disabled={!lookupId.trim()}>
          Open Cart
        </Button>
      </form>

      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in to view &amp; join Shared Carts</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span><code>GET /api/v1/groups</code> requires authentication.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : error ? (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Failed to load Shared Carts</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      ) : loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Card key={i}>
              <CardHeader>
                <Skeleton className="h-6 w-2/3" />
                <Skeleton className="h-4 w-1/2" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-14 w-full" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : groups.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Users className="mb-3 size-10 text-muted-foreground/50" />
            <p className="font-semibold">No open Shared Carts right now</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Start one for your campus gate and invite hostel mates to split delivery charges.
            </p>
            <Button className="mt-4" onClick={() => setCreateOpen(true)}>
              <Plus className="size-4" /> Start Shared Cart
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {groups.map((group) => {
            const rest = restaurantMap[group.restaurant_id]
            const isCreator = user?.id && String(group.creator_id) === String(user.id)
            return (
              <Card key={group.id} className="flex flex-col transition-shadow hover:shadow-md">
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <CardTitle className="truncate text-lg font-bold">
                        {rest?.name || `Restaurant ${formatShortId(group.restaurant_id)}`}
                      </CardTitle>
                      <CardDescription className="mt-1 flex items-center gap-1.5">
                        <MapPin className="size-3.5 shrink-0 text-primary" />
                        <span className="truncate">{group.delivery_gate}</span>
                      </CardDescription>
                    </div>
                    <Badge
                      variant={isCreator ? 'default' : 'outline'}
                      className={!isCreator ? 'border-success/40 bg-success/10 text-success' : ''}
                    >
                      {isCreator ? 'Admin' : group.status}
                    </Badge>
                  </div>
                </CardHeader>

                <CardContent className="space-y-2 text-sm">
                  <div className="flex items-center justify-between rounded-lg bg-muted/60 px-3 py-2">
                    <span className="flex items-center gap-1.5 text-muted-foreground">
                      <Clock className="size-4 text-primary" /> Time Left
                    </span>
                    <span className="font-bold">
                      {formatRelativeDeadline(group.deadline)}
                    </span>
                  </div>
                  <div className="flex justify-between text-xs text-muted-foreground">
                    <span>Closes: {formatDateTime(group.deadline)}</span>
                    {rest ? <span>Min {formatINR(rest.minimum_order)}</span> : null}
                  </div>
                </CardContent>

                <CardFooter className="mt-auto flex gap-2">
                  {isCreator ? (
                    <Button
                      className="w-full justify-between"
                      onClick={() => navigate(`/shared-cart/${encodeURIComponent(group.id)}`)}
                    >
                      Manage Cart <ArrowRight className="size-4" />
                    </Button>
                  ) : (
                    <Button
                      className="w-full justify-between"
                      disabled={joiningId === group.id}
                      onClick={() => handleJoinAndOpen(group.id)}
                    >
                      {joiningId === group.id ? 'Joining…' : 'Join & Add Items'}
                      <ArrowRight className="size-4" />
                    </Button>
                  )}
                </CardFooter>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
