import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  CreditCard,
  MapPin,
  Minus,
  Plus,
  RefreshCw,
  ShoppingBag,
  Trash2,
  Truck,
  Users,
  XCircle,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { isSupabaseConfigured, supabase } from '@/lib/supabase'
import {
  formatDateTime,
  formatINR,
  formatRelativeDeadline,
  formatShortId,
  formatStatusLabel,
} from '@/lib/format'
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
import { Progress } from '@/components/ui/progress'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

export function SharedCartDetailPage({ catalogue }) {
  const { groupId } = useParams()
  const navigate = useNavigate()
  const { user, isAuthenticated, setAuthDialogOpen, refreshNotifications } = useAuth()
  const { restaurants, loadMenu } = catalogue

  const [group, setGroup] = useState(null)
  const [menuItems, setMenuItems] = useState([])
  const [cartItems, setCartItems] = useState([])
  const [summary, setSummary] = useState(null)
  const [charges, setCharges] = useState(null)
  const [delivery, setDelivery] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [needsJoin, setNeedsJoin] = useState(false)
  const [busyItemId, setBusyItemId] = useState('')
  const [checkingOut, setCheckingOut] = useState(false)
  const [settlementNote, setSettlementNote] = useState(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000)
    return () => clearInterval(id)
  }, [])

  const restaurant = useMemo(
    () => restaurants.find((r) => r.id === group?.restaurant_id) || null,
    [restaurants, group],
  )

  const menuMap = useMemo(() => {
    const m = {}
    for (const item of menuItems) m[item.id] = item
    return m
  }, [menuItems])

  const loadAll = useCallback(async () => {
    if (!isAuthenticated || !groupId) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    setNeedsJoin(false)
    try {
      const grp = await api.getGroup(groupId)
      setGroup(grp)

      const menu = await loadMenu(grp.restaurant_id)
      setMenuItems(menu)

      try {
        const [items, sum] = await Promise.all([
          api.listCartItems(groupId),
          api.getGroupSummary(groupId),
        ])
        setCartItems(Array.isArray(items) ? items : [])
        setSummary(sum)
      } catch (err) {
        if (err?.status === 403) {
          setNeedsJoin(true)
          setCartItems([])
          setSummary(null)
        } else {
          throw err
        }
      }

      // Optional post-checkout endpoints
      api.getGroupCharges(groupId).then(setCharges).catch(() => setCharges(null))
      api.getGroupDelivery(groupId).then(setDelivery).catch(() => setDelivery(null))
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated, groupId, loadMenu])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  // Live Supabase Realtime sync for group_orders, cart_items, contributions & deliveries
  useEffect(() => {
    if (!isSupabaseConfigured || !supabase || !groupId || !isAuthenticated) return

    const channel = supabase
      .channel(`group:${groupId}`)
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'cart_items', filter: `group_order_id=eq.${groupId}` },
        () => loadAll(),
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'contributions', filter: `group_order_id=eq.${groupId}` },
        () => loadAll(),
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'group_orders', filter: `id=eq.${groupId}` },
        () => loadAll(),
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'deliveries', filter: `group_order_id=eq.${groupId}` },
        () => loadAll(),
      )
      .subscribe()

    return () => {
      supabase.removeChannel(channel)
    }
  }, [groupId, isAuthenticated, loadAll])

  const isCreator = Boolean(user?.id && group && String(group.creator_id) === String(user.id))
  const isOpen = group?.status === 'open'

  const handleJoin = async () => {
    try {
      await api.joinGroup(groupId)
      toast.success('Joined Shared Cart')
      await loadAll()
    } catch (err) {
      toast.error(err?.message || 'Could not join group')
    }
  }

  const handleAddItem = async (menuItemId) => {
    setBusyItemId(menuItemId)
    try {
      await api.addCartItem({
        group_order_id: groupId,
        menu_item_id: menuItemId,
        quantity: 1,
      })
      toast.success('Added to shared cart')
      await loadAll()
    } catch (err) {
      toast.error(err?.message || 'Failed to add item')
    } finally {
      setBusyItemId('')
    }
  }

  const handleUpdateQty = async (cartItem, nextQty) => {
    setBusyItemId(cartItem.id)
    try {
      if (nextQty <= 0) {
        await api.deleteCartItem(cartItem.id)
        toast.success('Item removed')
      } else {
        await api.updateCartItem(cartItem.id, nextQty)
      }
      await loadAll()
    } catch (err) {
      toast.error(err?.message || 'Failed to update cart item')
    } finally {
      setBusyItemId('')
    }
  }

  const handleCheckout = async () => {
    setCheckingOut(true)
    try {
      const res = await api.checkoutGroup(groupId)
      setSummary(res)
      toast.success('Shared Cart checked out! Delivery charges split & OTPs sent.')
      await Promise.all([loadAll(), refreshNotifications()])
    } catch (err) {
      toast.error(err?.message || 'Checkout failed')
    } finally {
      setCheckingOut(false)
    }
  }

  const handlePayShare = async () => {
    setSettlementNote(null)
    try {
      await api.payGroupShare(groupId)
      toast.success('Payment completed for your share')
      await loadAll()
    } catch (err) {
      setSettlementNote(err)
      toast.error(err?.message || 'Could not process share payment')
    }
  }

  const handleCancelShare = async () => {
    setSettlementNote(null)
    try {
      await api.cancelGroupShare(groupId)
      toast.success('Order cancelled; delivery share settled without penalty')
      await loadAll()
    } catch (err) {
      setSettlementNote(err)
      toast.error(err?.message || 'Could not cancel share')
    }
  }

  if (!isAuthenticated) {
    return (
      <Alert>
        <AlertCircle className="size-4" />
        <AlertTitle>Sign in required</AlertTitle>
        <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <span>Sign in to access Shared Cart {formatShortId(groupId)}.</span>
          <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
            Sign In
          </Button>
        </AlertDescription>
      </Alert>
    )
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (error || !group) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" asChild>
          <Link to="/shared-cart">
            <ArrowLeft className="size-4" /> Back to Shared Carts
          </Link>
        </Button>
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Shared Cart unavailable</AlertTitle>
          <AlertDescription>{error?.message || 'Group not found'}</AlertDescription>
        </Alert>
      </div>
    )
  }

  const totalAmount = Number(summary?.total_amount ?? 0)
  const minOrder = Number(summary?.minimum_order ?? restaurant?.minimum_order ?? 0)
  const minProgress = minOrder > 0 ? Math.min(100, Math.round((totalAmount / minOrder) * 100)) : 100

  return (
    <div className="space-y-6" data-tick={tick}>
      {/* Top Bar */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1.5">
          <Button variant="ghost" size="sm" className="-ml-2 mb-1" asChild>
            <Link to="/shared-cart">
              <ArrowLeft className="size-4" /> All Shared Carts
            </Link>
          </Button>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
              {restaurant?.name || `Group ${formatShortId(group.id)}`}
            </h1>
            <Badge
              variant={isOpen ? 'default' : 'secondary'}
              className={!isOpen ? 'bg-success/15 text-success' : ''}
            >
              {formatStatusLabel(group.status)}
            </Badge>
            {isCreator ? <Badge variant="outline">Cart Admin</Badge> : null}
          </div>
          <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <MapPin className="size-3.5 text-primary" /> {group.delivery_gate}
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3.5 text-primary" />
              {isOpen ? formatRelativeDeadline(group.deadline) : formatDateTime(group.deadline)}
            </span>
            <span className="font-mono text-xs">ID: {group.id}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="icon" onClick={loadAll} aria-label="Refresh cart">
            <RefreshCw className="size-4" />
          </Button>
          {delivery ? (
            <Button onClick={() => navigate(`/deliveries/${encodeURIComponent(delivery.id)}`)}>
              <Truck className="size-4" /> Track Delivery
            </Button>
          ) : null}
          {isCreator && isOpen && !needsJoin ? (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button disabled={!summary?.meets_minimum_order || totalAmount <= 0 || checkingOut}>
                  {checkingOut ? 'Closing…' : 'Close & Checkout Cart'}
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Close &amp; checkout Shared Cart?</AlertDialogTitle>
                  <AlertDialogDescription>
                    This calls <code>POST /api/v1/groups/{formatShortId(group.id)}/checkout</code>, locks the cart, calculates delivery fee shares, creates a delivery record, and sends parcel OTP codes to every participant.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Keep Open</AlertDialogCancel>
                  <AlertDialogAction onClick={handleCheckout}>
                    Confirm Checkout
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          ) : null}
        </div>
      </div>

      {/* Needs Join */}
      {needsJoin ? (
        <Alert>
          <Users className="size-4" />
          <AlertTitle>Join this Shared Cart to participate</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span>Only group members can view items and add dishes to this cart.</span>
            <Button size="sm" onClick={handleJoin}>
              Join Shared Cart
            </Button>
          </AlertDescription>
        </Alert>
      ) : (
        <Tabs defaultValue={isOpen ? 'menu' : 'charges'} className="space-y-4">
          <TabsList className="flex flex-wrap">
            <TabsTrigger value="menu">Menu ({menuItems.length})</TabsTrigger>
            <TabsTrigger value="cart">Shared Cart ({cartItems.length})</TabsTrigger>
            <TabsTrigger value="charges">Split &amp; Summary</TabsTrigger>
            <TabsTrigger value="settlement">Payment Window &amp; Policy</TabsTrigger>
          </TabsList>

          {/* Menu Tab */}
          <TabsContent value="menu" className="grid gap-4 lg:grid-cols-12">
            <div className="space-y-3 lg:col-span-8">
              {menuItems.length === 0 ? (
                <Card>
                  <CardContent className="py-12 text-center text-sm text-muted-foreground">
                    No menu items returned for this restaurant.
                  </CardContent>
                </Card>
              ) : (
                menuItems.map((item) => {
                  const myExisting = cartItems.find(
                    (ci) => ci.menu_item_id === item.id && String(ci.student_id) === String(user?.id),
                  )
                  return (
                    <Card key={item.id}>
                      <CardContent className="flex items-center justify-between gap-4 p-4">
                        <div className="min-w-0">
                          <p className="font-bold">{item.name}</p>
                          <p className="text-sm font-semibold text-foreground/85">
                            {formatINR(item.price)}
                          </p>
                          {!item.available ? (
                            <Badge variant="secondary" className="mt-1 text-[11px]">
                              Unavailable
                            </Badge>
                          ) : null}
                        </div>

                        {isOpen && item.available ? (
                          myExisting ? (
                            <div className="flex items-center gap-1.5 rounded-lg border border-primary/40 bg-accent px-1.5 py-1">
                              <Button
                                size="icon-xs"
                                variant="ghost"
                                disabled={busyItemId === myExisting.id}
                                onClick={() => handleUpdateQty(myExisting, myExisting.quantity - 1)}
                              >
                                <Minus className="size-3.5 text-primary" />
                              </Button>
                              <span className="w-6 text-center text-sm font-extrabold text-primary">
                                {myExisting.quantity}
                              </span>
                              <Button
                                size="icon-xs"
                                variant="ghost"
                                disabled={busyItemId === myExisting.id || myExisting.quantity >= 20}
                                onClick={() => handleUpdateQty(myExisting, myExisting.quantity + 1)}
                              >
                                <Plus className="size-3.5 text-primary" />
                              </Button>
                            </div>
                          ) : (
                            <Button
                              size="sm"
                              variant="outline"
                              className="border-primary/50 font-bold text-primary hover:bg-accent hover:text-primary"
                              disabled={busyItemId === item.id}
                              onClick={() => handleAddItem(item.id)}
                            >
                              <Plus className="size-3.5" /> Add
                            </Button>
                          )
                        ) : (
                          <Badge variant="outline">Closed</Badge>
                        )}
                      </CardContent>
                    </Card>
                  )
                })
              )}
            </div>

            {/* Sticky Summary Sidebar */}
            <div className="lg:col-span-4">
              <Card className="sticky top-24">
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center justify-between text-lg font-bold">
                    <span className="flex items-center gap-2">
                      <ShoppingBag className="size-4 text-primary" /> Group Total
                    </span>
                    <span>{formatINR(totalAmount)}</span>
                  </CardTitle>
                  <CardDescription>
                    Minimum order {formatINR(minOrder)}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-1.5">
                    <Progress value={minProgress} />
                    <p className="text-xs font-medium">
                      {summary?.meets_minimum_order ? (
                        <span className="inline-flex items-center gap-1 text-success">
                          <CheckCircle2 className="size-3.5" /> Minimum order met!
                        </span>
                      ) : (
                        <span className="text-muted-foreground">
                          Add {formatINR(Math.max(0, minOrder - totalAmount))} more to unlock checkout
                        </span>
                      )}
                    </p>
                  </div>

                  <Separator />

                  <div className="space-y-2 text-sm">
                    <p className="font-semibold">
                      Participants ({summary?.contributions?.length || 0})
                    </p>
                    {(summary?.contributions || []).map((c) => (
                      <div key={c.student_id} className="flex items-center justify-between">
                        <span className="font-mono text-xs text-muted-foreground">
                          {String(c.student_id) === String(user?.id)
                            ? 'You'
                            : formatShortId(c.student_id)}
                        </span>
                        <span className="font-semibold">{formatINR(c.amount)}</span>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          {/* Shared Cart Items Tab */}
          <TabsContent value="cart">
            <Card>
              <CardHeader>
                <CardTitle>All Items in Shared Cart</CardTitle>
                <CardDescription>
                  You can edit or remove your own items while the cart is open.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {cartItems.length === 0 ? (
                  <p className="py-10 text-center text-sm text-muted-foreground">
                    No items added yet. Switch to the Menu tab to add dishes.
                  </p>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Item</TableHead>
                        <TableHead>Added By</TableHead>
                        <TableHead>Qty</TableHead>
                        <TableHead className="text-right">Subtotal</TableHead>
                        <TableHead className="w-[60px]" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {cartItems.map((ci) => {
                        const m = menuMap[ci.menu_item_id]
                        const isMine = String(ci.student_id) === String(user?.id)
                        return (
                          <TableRow key={ci.id}>
                            <TableCell className="font-medium">
                              {m?.name || formatShortId(ci.menu_item_id)}
                            </TableCell>
                            <TableCell>
                              <Badge variant={isMine ? 'default' : 'outline'} className="font-mono text-[11px]">
                                {isMine ? 'You' : formatShortId(ci.student_id)}
                              </Badge>
                            </TableCell>
                            <TableCell>
                              {isMine && isOpen ? (
                                <div className="flex items-center gap-1">
                                  <Button
                                    size="icon-xs"
                                    variant="outline"
                                    disabled={busyItemId === ci.id}
                                    onClick={() => handleUpdateQty(ci, ci.quantity - 1)}
                                  >
                                    <Minus className="size-3" />
                                  </Button>
                                  <span className="w-5 text-center text-xs font-bold">
                                    {ci.quantity}
                                  </span>
                                  <Button
                                    size="icon-xs"
                                    variant="outline"
                                    disabled={busyItemId === ci.id || ci.quantity >= 20}
                                    onClick={() => handleUpdateQty(ci, ci.quantity + 1)}
                                  >
                                    <Plus className="size-3" />
                                  </Button>
                                </div>
                              ) : (
                                ci.quantity
                              )}
                            </TableCell>
                            <TableCell className="text-right font-semibold">
                              {m ? formatINR(Number(m.price) * ci.quantity) : '—'}
                            </TableCell>
                            <TableCell className="text-right">
                              {isMine && isOpen ? (
                                <Button
                                  size="icon-xs"
                                  variant="ghost"
                                  className="text-destructive hover:text-destructive"
                                  disabled={busyItemId === ci.id}
                                  onClick={() => handleUpdateQty(ci, 0)}
                                >
                                  <Trash2 className="size-3.5" />
                                </Button>
                              ) : null}
                            </TableCell>
                          </TableRow>
                        )
                      })}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Split & Summary Tab */}
          <TabsContent value="charges" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>Per-Student Billing Breakdown</CardTitle>
                <CardDescription>
                  {charges
                    ? `Delivery fee ${formatINR(charges.total_delivery_fee)} split using "${charges.allocation_method}" allocation (exact paise math).`
                    : 'Delivery charge split becomes available after the cart admin checks out.'}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {charges ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Student</TableHead>
                        <TableHead className="text-right">Food Subtotal</TableHead>
                        <TableHead className="text-right">Delivery Share</TableHead>
                        <TableHead className="text-right">Total Due</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {charges.breakdown.map((row) => (
                        <TableRow key={row.student_id}>
                          <TableCell className="font-mono text-xs">
                            {String(row.student_id) === String(user?.id)
                              ? 'You'
                              : formatShortId(row.student_id)}
                          </TableCell>
                          <TableCell className="text-right">{formatINR(row.food_subtotal)}</TableCell>
                          <TableCell className="text-right">{formatINR(row.delivery_fee_share)}</TableCell>
                          <TableCell className="text-right font-bold">
                            {formatINR(row.total_contribution)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Student</TableHead>
                        <TableHead>Payment Status</TableHead>
                        <TableHead className="text-right">Food Amount</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(summary?.contributions || []).map((c) => (
                        <TableRow key={c.student_id}>
                          <TableCell className="font-mono text-xs">
                            {String(c.student_id) === String(user?.id)
                              ? 'You'
                              : formatShortId(c.student_id)}
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline">{c.payment_status}</Badge>
                          </TableCell>
                          <TableCell className="text-right font-bold">
                            {formatINR(c.amount)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Payment Window & Backoff Policy Tab */}
          <TabsContent value="settlement" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>Settle Your Share or Cancel Safely</CardTitle>
                <CardDescription>
                  Once the cart closes, pay your food + delivery share within the payment window. If you need to back out, pay only your share of delivery to avoid a backoff penalty on your next purchase.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {settlementNote ? (
                  <Alert variant={settlementNote.isNotImplemented ? 'default' : 'destructive'}>
                    <AlertCircle className="size-4" />
                    <AlertTitle>
                      {settlementNote.isNotImplemented
                        ? 'Settlement endpoint not deployed yet'
                        : 'Action failed'}
                    </AlertTitle>
                    <AlertDescription>
                      {settlementNote.message}
                      {settlementNote.isNotImplemented ? (
                        <span className="mt-1 block text-xs text-muted-foreground">
                          Backend routes needed: <code>POST /api/v1/groups/&#123;id&#125;/pay</code>,{' '}
                          <code>POST /api/v1/groups/&#123;id&#125;/cancel-share</code>, and{' '}
                          <code>GET /api/v1/students/me/penalties</code>.
                        </span>
                      ) : null}
                    </AlertDescription>
                  </Alert>
                ) : null}

                <div className="grid gap-3 sm:grid-cols-2">
                  <Button className="w-full" onClick={handlePayShare}>
                    <CreditCard className="size-4" /> Pay Order + Delivery Share
                  </Button>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="outline" className="w-full border-destructive/40 text-destructive hover:bg-destructive/10 hover:text-destructive">
                        <XCircle className="size-4" /> Cancel Order (Pay Delivery Share Only)
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Cancel your order without penalty?</AlertDialogTitle>
                        <AlertDialogDescription>
                          You will only be charged your allocated share of the delivery fee so remaining students aren&apos;t affected, and no backoff penalty will be added to your next order.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Keep Order</AlertDialogCancel>
                        <AlertDialogAction onClick={handleCancelShare}>
                          Confirm Cancel
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>
              </CardContent>
              <CardFooter className="text-xs text-muted-foreground">
                If the payment window expires without payment, the platform covers the cost upfront and adds the backoff penalty to your next purchase.
              </CardFooter>
            </Card>
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}
