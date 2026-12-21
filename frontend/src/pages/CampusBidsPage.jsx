import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  Clock,
  Gavel,
  IndianRupee,
  MapPin,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  Users,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { formatDateTime, formatINR, formatRelativeDeadline } from '@/lib/format'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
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
import { Progress } from '@/components/ui/progress'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Slider } from '@/components/ui/slider'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'

export function CampusBidsPage({ catalogue }) {
  const navigate = useNavigate()
  const { isAuthenticated, setAuthDialogOpen, selectedGate } = useAuth()
  const { gates, restaurants } = catalogue

  const [bids, setBids] = useState([])
  const [livePools, setLivePools] = useState([])
  const [loading, setLoading] = useState(false)
  const [apiError, setApiError] = useState(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const restaurantMap = useMemo(() => {
    const m = {}
    for (const r of restaurants) m[r.id] = r
    return m
  }, [restaurants])

  // New Bid Request Form
  const [preferences, setPreferences] = useState('')
  const [budget, setBudget] = useState([250])
  const [deliveryGate, setDeliveryGate] = useState(selectedGate || '')
  const [deliveryTime, setDeliveryTime] = useState('')
  const [preferredRestaurant, setPreferredRestaurant] = useState('any')
  const [dietary, setDietary] = useState('any')

  useEffect(() => {
    if (selectedGate && !deliveryGate) setDeliveryGate(selectedGate)
  }, [selectedGate, deliveryGate])

  const loadBids = useCallback(async () => {
    if (!isAuthenticated) {
      setBids([])
      setLivePools([])
      setApiError(null)
      return
    }
    setLoading(true)
    setApiError(null)
    // Load live campus pools from existing GET /api/v1/groups in parallel
    api
      .listGroups()
      .then((list) => setLivePools(Array.isArray(list) ? list : []))
      .catch(() => setLivePools([]))

    try {
      const data = await api.listBids()
      setBids(Array.isArray(data) ? data : [])
    } catch (err) {
      setApiError(err)
      setBids([])
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadBids()
  }, [loadBids])

  const handleCreateBid = async (e) => {
    e.preventDefault()
    if (!isAuthenticated) {
      setAuthDialogOpen(true)
      return
    }
    setSubmitting(true)
    try {
      await api.createBidRequest({
        preferences: preferences.trim(),
        budget: Number(budget[0]),
        delivery_gate: deliveryGate,
        preferred_delivery_time: deliveryTime ? new Date(deliveryTime).toISOString() : null,
        restaurant_id: preferredRestaurant === 'any' ? null : preferredRestaurant,
        dietary: dietary === 'any' ? null : dietary,
      })
      toast.success('Bid request submitted to nearby restaurants')
      setCreateOpen(false)
      setPreferences('')
      await loadBids()
    } catch (err) {
      toast.error(err?.message || 'Could not create bid request')
      if (err?.isNotImplemented) setApiError(err)
    } finally {
      setSubmitting(false)
    }
  }

  const handleJoinBid = async (bidId) => {
    try {
      await api.joinBidPool(bidId, {})
      toast.success('Joined Campus Bid pool')
      await loadBids()
    } catch (err) {
      toast.error(err?.message || 'Could not join bid pool')
    }
  }

  const handleCommitOffer = async (bidId, offerId) => {
    try {
      await api.commitBidOffer(bidId, offerId)
      toast.success('Commitment token locked for this offer')
      await loadBids()
    } catch (err) {
      toast.error(err?.message || 'Could not commit to offer')
    }
  }

  const handleCancelCommitment = async (bidId) => {
    try {
      await api.cancelBidCommitment(bidId)
      toast.success('Bid commitment cancelled')
      await loadBids()
    } catch (err) {
      toast.error(err?.message || 'Could not cancel commitment')
    }
  }

  const openBids = bids.filter((b) => b.status === 'open' || b.status === 'bidding')
  const myBids = bids.filter((b) => b.has_joined || b.is_creator)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Gavel className="size-6 text-primary" />
            <h1 className="text-3xl font-extrabold tracking-tight">Campus Bids</h1>
            <Badge variant="outline" className="border-primary/40 text-primary">
              Reverse Auction
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Verified students submit preferences, budget, and delivery time. Restaurants compete with discounted bulk offers that drop further as more students join.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon" onClick={loadBids} aria-label="Refresh bids">
            <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogTrigger asChild>
              <Button className="font-semibold">
                <Plus className="size-4" /> Request a Bid
              </Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-lg">
              <DialogHeader>
                <DialogTitle>Create Campus Bid Request</DialogTitle>
                <DialogDescription>
                  Specify your meal preferences, target budget, and delivery slot. Swiggy aggregates matching student requests so restaurants can bid bulk discounts.
                </DialogDescription>
              </DialogHeader>
              <form onSubmit={handleCreateBid} className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="bid-prefs">Food preferences</Label>
                  <Textarea
                    id="bid-prefs"
                    placeholder="Describe cuisine, dishes, portion size, or spice preference…"
                    value={preferences}
                    onChange={(e) => setPreferences(e.target.value)}
                    required
                  />
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label>Target Budget per student</Label>
                    <Badge variant="secondary" className="font-bold">
                      {formatINR(budget[0])}
                    </Badge>
                  </div>
                  <Slider
                    min={80}
                    max={1000}
                    step={10}
                    value={budget}
                    onValueChange={setBudget}
                  />
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>Campus Gate</Label>
                    <Select value={deliveryGate} onValueChange={setDeliveryGate} required>
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="Select gate" />
                      </SelectTrigger>
                      <SelectContent>
                        {gates.map((g) => (
                          <SelectItem key={g.id} value={g.gate_name}>
                            {g.gate_name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label>Dietary Preference</Label>
                    <Select value={dietary} onValueChange={setDietary}>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="any">Any</SelectItem>
                        <SelectItem value="veg">Veg</SelectItem>
                        <SelectItem value="non-veg">Non-Veg</SelectItem>
                        <SelectItem value="jain">Jain</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="bid-time">Preferred Delivery Time</Label>
                    <Input
                      id="bid-time"
                      type="datetime-local"
                      value={deliveryTime}
                      onChange={(e) => setDeliveryTime(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label>Restaurant (optional)</Label>
                    <Select value={preferredRestaurant} onValueChange={setPreferredRestaurant}>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="any">Open to all nearby</SelectItem>
                        {restaurants.map((r) => (
                          <SelectItem key={r.id} value={r.id}>
                            {r.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <DialogFooter>
                  <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={submitting}>
                    {submitting ? 'Submitting…' : 'Submit Bid Request'}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* How Commitment Token Works */}
      <Accordion type="single" collapsible className="rounded-xl border bg-card px-4">
        <AccordionItem value="policy" className="border-b-0">
          <AccordionTrigger className="text-sm font-bold hover:no-underline">
            <span className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-success" />
              How Campus Bids &amp; Commitment Tokens work
            </span>
          </AccordionTrigger>
          <AccordionContent className="grid gap-3 pb-4 text-sm text-muted-foreground sm:grid-cols-3">
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Adjusted against bill</p>
              <p className="mt-1">Your small commitment token is deducted directly from your final order bill when the winning bid executes.</p>
            </div>
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Refunded if deal fails</p>
              <p className="mt-1">If minimum student count isn&apos;t met or no restaurant accepts, 100% of the token is refunded automatically.</p>
            </div>
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="font-semibold text-foreground">Forfeited on voluntary cancel</p>
              <p className="mt-1">Cancelling voluntarily after committing forfeits the token to protect bulk pricing for the remaining students.</p>
            </div>
          </AccordionContent>
        </AccordionItem>
      </Accordion>

      {/* Auth / Backend Status */}
      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in required</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span>Sign in as a verified student to view live bid pools and submit requests.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : apiError ? (
        <Alert variant={apiError.isNotImplemented ? 'default' : 'destructive'}>
          <AlertCircle className="size-4" />
          <AlertTitle>
            {apiError.isNotImplemented
              ? 'Backend endpoint not deployed yet (/api/v1/bids)'
              : 'Unable to load Campus Bids'}
          </AlertTitle>
          <AlertDescription className="space-y-1">
            <p>{apiError.message}</p>
            {apiError.isNotImplemented ? (
              <p className="text-xs text-muted-foreground">
                No mock data is hardcoded. Once the backend implements{' '}
                <code>GET/POST /api/v1/bids</code>,{' '}
                <code>POST /api/v1/bids/&#123;id&#125;/join</code>,{' '}
                <code>POST /api/v1/bids/&#123;id&#125;/offers/&#123;offerId&#125;/commit</code>, and{' '}
                <code>POST /api/v1/bids/&#123;id&#125;/cancel</code>, live competing bids will render automatically here.
              </p>
            ) : null}
          </AlertDescription>
        </Alert>
      ) : null}

      {/* Bid Pools Tabs */}
      <Tabs defaultValue="live-pools" className="space-y-4">
        <TabsList className="flex flex-wrap">
          <TabsTrigger value="live-pools">
            Active Campus Pools ({livePools.length})
          </TabsTrigger>
          <TabsTrigger value="open">Auction Bids ({openBids.length})</TabsTrigger>
          <TabsTrigger value="mine">My Bids ({myBids.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="live-pools" className="space-y-4">
          {livePools.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-12 text-center">
                <Users className="mb-3 size-10 text-muted-foreground/50" />
                <p className="font-semibold">No active campus pools right now</p>
                <p className="mt-1 max-w-md text-sm text-muted-foreground">
                  Powered by the live <code>GET /api/v1/groups</code> endpoint. Start a pool or use AI Chat to Cart to bundle dishes for your gate.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  <Button onClick={() => navigate('/shared-cart')}>
                    Start Campus Pool
                  </Button>
                  <Button variant="outline" onClick={() => navigate('/chat-to-cart')}>
                    <Sparkles className="size-4" /> Plan with AI
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {livePools.map((pool) => {
                const rest = restaurantMap[pool.restaurant_id]
                return (
                  <Card key={pool.id} className="flex flex-col">
                    <CardHeader className="pb-2">
                      <div className="flex items-start justify-between gap-2">
                        <CardTitle className="truncate text-lg font-bold">
                          {rest?.name || 'Campus Restaurant'}
                        </CardTitle>
                        <Badge variant="outline" className="border-success/40 bg-success/10 text-success">
                          Live Pool
                        </Badge>
                      </div>
                      <CardDescription className="flex items-center gap-1.5">
                        <MapPin className="size-3.5 text-primary" />
                        {pool.delivery_gate}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="text-sm">
                      <div className="flex items-center justify-between rounded-lg bg-muted/60 px-3 py-2">
                        <span className="flex items-center gap-1 text-muted-foreground">
                          <Clock className="size-3.5 text-primary" /> Closes
                        </span>
                        <span className="font-bold">
                          {formatRelativeDeadline(pool.deadline) || formatDateTime(pool.deadline)}
                        </span>
                      </div>
                    </CardContent>
                    <CardFooter className="mt-auto">
                      <Button
                        className="w-full justify-between"
                        onClick={() => navigate(`/shared-cart/${encodeURIComponent(pool.id)}`)}
                      >
                        Join Pool <ArrowRight className="size-4" />
                      </Button>
                    </CardFooter>
                  </Card>
                )
              })}
            </div>
          )}
        </TabsContent>

        {[
          { key: 'open', list: openBids, emptyLabel: 'No open campus bid pools yet.' },
          { key: 'mine', list: myBids, emptyLabel: 'You have not joined or created any bid pools yet.' },
        ].map(({ key, list, emptyLabel }) => (
          <TabsContent key={key} value={key} className="space-y-4">
            {loading ? (
              <div className="grid gap-4 md:grid-cols-2">
                {[1, 2].map((i) => (
                  <Card key={i}>
                    <CardHeader>
                      <Skeleton className="h-6 w-1/2" />
                      <Skeleton className="h-4 w-3/4" />
                    </CardHeader>
                    <CardContent>
                      <Skeleton className="h-20 w-full" />
                    </CardContent>
                  </Card>
                ))}
              </div>
            ) : list.length === 0 ? (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-14 text-center">
                  <TrendingDown className="mb-3 size-10 text-muted-foreground/50" />
                  <p className="font-semibold">{emptyLabel}</p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Live bid pools are fetched exclusively from <code>GET /api/v1/bids</code>.
                  </p>
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {list.map((bid) => {
                  const joined = Number(bid.participant_count ?? 0)
                  const target = Math.max(1, Number((bid.target_count ?? joined) || 1))
                  const progress = Math.min(100, Math.round((joined / target) * 100))

                  return (
                    <Card key={bid.id} className="flex flex-col">
                      <CardHeader>
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <CardTitle className="text-lg font-bold">
                              {bid.title || bid.preferences}
                            </CardTitle>
                            <CardDescription className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                              <span className="inline-flex items-center gap-1">
                                <Clock className="size-3.5" />
                                {formatRelativeDeadline(bid.preferred_delivery_time) || formatDateTime(bid.preferred_delivery_time)}
                              </span>
                              <span className="inline-flex items-center gap-1">
                                <IndianRupee className="size-3.5" />
                                Budget {formatINR(bid.budget)}
                              </span>
                            </CardDescription>
                          </div>
                          <Badge>{bid.status}</Badge>
                        </div>
                      </CardHeader>

                      <CardContent className="space-y-4">
                        <div className="space-y-1.5">
                          <div className="flex justify-between text-xs font-medium">
                            <span className="flex items-center gap-1">
                              <Users className="size-3.5 text-primary" />
                              {joined} / {target} students joined
                            </span>
                            <span>{progress}%</span>
                          </div>
                          <Progress value={progress} />
                        </div>

                        {Array.isArray(bid.offers) && bid.offers.length > 0 ? (
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead>Restaurant</TableHead>
                                <TableHead>Bid Price</TableHead>
                                <TableHead className="text-right">Action</TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {bid.offers.map((offer) => (
                                <TableRow key={offer.id}>
                                  <TableCell className="font-medium">
                                    {offer.restaurant_name}
                                  </TableCell>
                                  <TableCell>
                                    {formatINR(offer.unit_price)}
                                  </TableCell>
                                  <TableCell className="text-right">
                                    <Button
                                      size="sm"
                                      onClick={() => handleCommitOffer(bid.id, offer.id)}
                                    >
                                      Commit {formatINR(offer.commitment_token)}
                                    </Button>
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        ) : null}
                      </CardContent>

                      <CardFooter className="mt-auto flex justify-between gap-2">
                        {bid.has_committed ? (
                          <AlertDialog>
                            <AlertDialogTrigger asChild>
                              <Button variant="destructive" size="sm">
                                Cancel Commitment
                              </Button>
                            </AlertDialogTrigger>
                            <AlertDialogContent>
                              <AlertDialogHeader>
                                <AlertDialogTitle>Forfeit commitment token?</AlertDialogTitle>
                                <AlertDialogDescription>
                                  Voluntarily cancelling after committing forfeits your commitment token ({formatINR(bid.commitment_token)}).
                                </AlertDialogDescription>
                              </AlertDialogHeader>
                              <AlertDialogFooter>
                                <AlertDialogCancel>Keep Commitment</AlertDialogCancel>
                                <AlertDialogAction
                                  className="bg-destructive text-white hover:bg-destructive/90"
                                  onClick={() => handleCancelCommitment(bid.id)}
                                >
                                  Forfeit &amp; Cancel
                                </AlertDialogAction>
                              </AlertDialogFooter>
                            </AlertDialogContent>
                          </AlertDialog>
                        ) : (
                          <Button size="sm" onClick={() => handleJoinBid(bid.id)}>
                            Join Pool
                          </Button>
                        )}
                      </CardFooter>
                    </Card>
                  )
                })}
              </div>
            )}
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}
