import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeftRight,
  Bot,
  Minus,
  Plus,
  Send,
  ShoppingCart,
  Sparkles,
  Trash2,
  User,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { formatINR, formatShortId, toLocalDateTimeInput } from '@/lib/format'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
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
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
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
import { Textarea } from '@/components/ui/textarea'

const PREFERENCE_TAGS = ['veg', 'vegetarian', 'chicken', 'paneer', 'spicy', 'pizza', 'biryani', 'bowl']

export function ChatToCartPage({ catalogue }) {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { isAuthenticated, setAuthDialogOpen, selectedGate } = useAuth()
  const { restaurants, gates, loadMenu } = catalogue

  const [restaurantId, setRestaurantId] = useState(searchParams.get('restaurant') || '')
  const [menuItems, setMenuItems] = useState([])
  const [menuLoading, setMenuLoading] = useState(false)

  const [prompt, setPrompt] = useState('')
  const [budget, setBudget] = useState('')
  const [groupSize, setGroupSize] = useState('')
  const [selectedPrefs, setSelectedPrefs] = useState([])
  const [messages, setMessages] = useState([])
  const [sending, setSending] = useState(false)

  const [plannedItems, setPlannedItems] = useState([])
  const [swapTargetIndex, setSwapTargetIndex] = useState(null)

  const [openGroups, setOpenGroups] = useState([])
  const [targetGroupId, setTargetGroupId] = useState('new')
  const [checkoutBusy, setCheckoutBusy] = useState(false)

  // Default to first restaurant once loaded
  useEffect(() => {
    if (!restaurantId && restaurants.length > 0) {
      setRestaurantId(restaurants[0].id)
    }
  }, [restaurants, restaurantId])

  // Load menu whenever restaurant changes
  useEffect(() => {
    if (!restaurantId) return
    setMenuLoading(true)
    loadMenu(restaurantId)
      .then((items) => setMenuItems(items))
      .catch((err) => toast.error(err?.message || 'Failed to load restaurant menu'))
      .finally(() => setMenuLoading(false))
  }, [restaurantId, loadMenu])

  // Load open shared carts so user can push planned items right in
  const refreshGroups = useCallback(async () => {
    if (!isAuthenticated) {
      setOpenGroups([])
      return
    }
    try {
      const list = await api.listGroups()
      setOpenGroups(Array.isArray(list) ? list : [])
    } catch {
      setOpenGroups([])
    }
  }, [isAuthenticated])

  useEffect(() => {
    refreshGroups()
  }, [refreshGroups])

  const compatibleGroups = useMemo(
    () => openGroups.filter((g) => g.restaurant_id === restaurantId && g.status === 'open'),
    [openGroups, restaurantId],
  )

  useEffect(() => {
    if (compatibleGroups.length > 0 && targetGroupId === 'new') {
      // keep user choice unless previous target is invalid
      return
    }
    if (targetGroupId !== 'new' && !compatibleGroups.some((g) => g.id === targetGroupId)) {
      setTargetGroupId('new')
    }
  }, [compatibleGroups, targetGroupId])

  const activeRestaurant = useMemo(
    () => restaurants.find((r) => r.id === restaurantId) || null,
    [restaurants, restaurantId],
  )

  const subtotal = useMemo(
    () => plannedItems.reduce((sum, item) => sum + Number(item.price) * Number(item.quantity), 0),
    [plannedItems],
  )

  const togglePref = (pref) => {
    setSelectedPrefs((prev) =>
      prev.includes(pref) ? prev.filter((p) => p !== pref) : [...prev, pref],
    )
  }

  const handleSend = async (e) => {
    e.preventDefault()
    if (!isAuthenticated) {
      setAuthDialogOpen(true)
      return
    }
    if (!restaurantId) {
      toast.error('Please select a restaurant first')
      return
    }
    const text = prompt.trim()
    if (text.length < 2) {
      toast.error('Describe what meal you want to plan')
      return
    }

    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      text,
      meta: [
        budget ? `Budget ${formatINR(budget)}` : null,
        groupSize ? `${groupSize} people` : null,
        selectedPrefs.length ? selectedPrefs.join(', ') : null,
      ]
        .filter(Boolean)
        .join(' • '),
    }
    setMessages((prev) => [...prev, userMsg])
    setPrompt('')
    setSending(true)

    try {
      const payload = {
        restaurant_id: restaurantId,
        request: text,
        preferences: selectedPrefs,
      }
      if (budget && Number(budget) > 0) payload.budget = Number(budget)
      if (groupSize && Number(groupSize) >= 1) payload.group_size = Number(groupSize)

      const res = await api.getRecommendations(payload)
      const recs = Array.isArray(res?.recommendations) ? res.recommendations : []

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res?.explanation || 'Here are your recommended items.',
          items: recs,
        },
      ])

      if (recs.length > 0) {
        setPlannedItems(
          recs.map((item) => ({
            id: item.id,
            name: item.name,
            price: Number(item.price),
            quantity: Math.max(1, Math.min(20, Number(item.quantity || 1))),
          })),
        )
        toast.success(`Planned ${recs.length} item(s) within budget`)
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'error',
          text: err?.message || 'Failed to generate recommendations',
        },
      ])
      toast.error(err?.message || 'Recommendation failed')
    } finally {
      setSending(false)
    }
  }

  const updateQty = (index, delta) => {
    setPlannedItems((prev) =>
      prev.map((item, i) =>
        i === index
          ? { ...item, quantity: Math.max(1, Math.min(20, item.quantity + delta)) }
          : item,
      ),
    )
  }

  const removeItem = (index) => {
    setPlannedItems((prev) => prev.filter((_, i) => i !== index))
  }

  const swapItem = (index, replacement) => {
    setPlannedItems((prev) =>
      prev.map((item, i) =>
        i === index
          ? {
              id: replacement.id,
              name: replacement.name,
              price: Number(replacement.price),
              quantity: item.quantity,
            }
          : item,
      ),
    )
    setSwapTargetIndex(null)
    toast.success(`Swapped with ${replacement.name}`)
  }

  const handleAddPlannedToCart = async () => {
    if (!isAuthenticated) {
      setAuthDialogOpen(true)
      return
    }
    if (plannedItems.length === 0) return

    setCheckoutBusy(true)
    try {
      let groupId = targetGroupId
      if (groupId === 'new') {
        const gate = selectedGate || gates[0]?.gate_name
        if (!gate) {
          throw new Error('No delivery gate available. Select a campus gate first.')
        }
        const created = await api.createGroup({
          restaurant_id: restaurantId,
          delivery_gate: gate,
          deadline: new Date(toLocalDateTimeInput(45)).toISOString(),
        })
        groupId = created.id
        toast.success(`Created Shared Cart ${formatShortId(groupId)}`)
      } else {
        await api.joinGroup(groupId)
      }

      for (const item of plannedItems) {
        await api.addCartItem({
          group_order_id: groupId,
          menu_item_id: item.id,
          quantity: item.quantity,
        })
      }

      toast.success(`Added ${plannedItems.length} item(s) to cart`)
      navigate(`/shared-cart/${encodeURIComponent(groupId)}`)
    } catch (err) {
      toast.error(err?.message || 'Could not add items to cart')
    } finally {
      setCheckoutBusy(false)
    }
  }

  const availableMenu = menuItems.filter((m) => m.available)

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <Sparkles className="size-6 text-primary" />
          <h1 className="text-3xl font-extrabold tracking-tight">Chat to Cart</h1>
          <Badge variant="outline" className="border-success/40 bg-success/10 text-success">
            Live AI • /recommendations
          </Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Powered by LangGraph + Gemini on your real restaurant menus. Describe what you need, then customize, swap items, and send straight to a Shared Cart.
        </p>
      </div>

      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in to run AI meal planning</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span><code>POST /api/v1/recommendations</code> requires a student Bearer token.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: AI Chat Panel */}
        <Card className="flex flex-col lg:col-span-7">
          <CardHeader className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5 sm:col-span-1">
                <Label>Restaurant</Label>
                <Select
                  value={restaurantId || undefined}
                  onValueChange={(val) => {
                    setRestaurantId(val)
                    setPlannedItems([])
                  }}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Choose restaurant" />
                  </SelectTrigger>
                  <SelectContent>
                    {restaurants.map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {r.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ctc-budget">Budget (₹)</Label>
                <Input
                  id="ctc-budget"
                  type="number"
                  min={1}
                  placeholder="Optional"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ctc-size">Group Size</Label>
                <Input
                  id="ctc-size"
                  type="number"
                  min={1}
                  max={50}
                  placeholder="Optional"
                  value={groupSize}
                  onChange={(e) => setGroupSize(e.target.value)}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-medium text-muted-foreground">Preferences:</span>
              {PREFERENCE_TAGS.map((tag) => {
                const active = selectedPrefs.includes(tag)
                return (
                  <Badge
                    key={tag}
                    variant={active ? 'default' : 'outline'}
                    className="cursor-pointer capitalize"
                    onClick={() => togglePref(tag)}
                  >
                    {tag}
                  </Badge>
                )
              })}
            </div>
          </CardHeader>

          <Separator />

          <ScrollArea className="h-[340px] px-6 py-4">
            {messages.length === 0 ? (
              <div className="flex h-[290px] flex-col items-center justify-center text-center">
                <span className="mb-3 inline-flex size-12 items-center justify-center rounded-2xl bg-accent text-primary">
                  <Bot className="size-6" />
                </span>
                <p className="font-bold">Describe your meal plan in plain English</p>
                <p className="mt-1 max-w-md text-sm text-muted-foreground">
                  {activeRestaurant
                    ? `Ask for dishes from ${activeRestaurant.name}'s live menu (${menuLoading ? 'loading…' : `${availableMenu.length} available items`}).`
                    : 'Select a restaurant above to begin.'}
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex gap-3 ${msg.role === 'user' ? 'flex-row-reverse' : ''}`}
                  >
                    <Avatar className="size-8 shrink-0">
                      <AvatarFallback
                        className={
                          msg.role === 'user'
                            ? 'bg-secondary text-secondary-foreground'
                            : msg.role === 'error'
                              ? 'bg-destructive text-white'
                              : 'bg-primary text-primary-foreground'
                        }
                      >
                        {msg.role === 'user' ? <User className="size-4" /> : <Bot className="size-4" />}
                      </AvatarFallback>
                    </Avatar>
                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
                        msg.role === 'user'
                          ? 'bg-primary text-primary-foreground'
                          : msg.role === 'error'
                            ? 'border border-destructive/30 bg-destructive/10 text-destructive'
                            : 'bg-muted text-foreground'
                      }`}
                    >
                      <p className="leading-relaxed">{msg.text}</p>
                      {msg.meta ? (
                        <p className="mt-1 text-[11px] opacity-80">{msg.meta}</p>
                      ) : null}
                      {msg.items?.length > 0 ? (
                        <div className="mt-2.5 flex flex-wrap gap-1.5">
                          {msg.items.map((it) => (
                            <Badge key={it.id} variant="secondary" className="font-medium">
                              {it.quantity}× {it.name} ({formatINR(it.price)})
                            </Badge>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  </div>
                ))}
                {sending ? (
                  <div className="flex items-center gap-3">
                    <Avatar className="size-8">
                      <AvatarFallback className="bg-primary text-primary-foreground">
                        <Bot className="size-4" />
                      </AvatarFallback>
                    </Avatar>
                    <Skeleton className="h-10 w-56 rounded-2xl" />
                  </div>
                ) : null}
              </div>
            )}
          </ScrollArea>

          <Separator />

          <CardFooter className="pt-4">
            <form onSubmit={handleSend} className="flex w-full gap-2">
              <Textarea
                rows={2}
                placeholder="e.g. Plan a dinner for 4 under ₹600 with spicy veg options and a dessert"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                className="min-h-[52px] resize-none"
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    handleSend(e)
                  }
                }}
              />
              <Button type="submit" size="lg" className="h-auto px-5" disabled={sending || !restaurantId}>
                <Send className="size-4" />
              </Button>
            </form>
          </CardFooter>
        </Card>

        {/* Right: Planned Cart & Customization */}
        <Card className="flex flex-col lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center justify-between text-xl font-bold">
              <span className="flex items-center gap-2">
                <ShoppingCart className="size-5 text-primary" />
                Planned Cart
              </span>
              {plannedItems.length > 0 ? (
                <Badge variant="secondary">{plannedItems.length} items</Badge>
              ) : null}
            </CardTitle>
            <CardDescription>
              Swap items with any dish from {activeRestaurant?.name || 'the menu'}, tweak quantities, then push to a Shared Cart.
            </CardDescription>
          </CardHeader>

          <CardContent className="flex-1 space-y-4">
            {plannedItems.length === 0 ? (
              <div className="rounded-xl border border-dashed py-12 text-center">
                <p className="font-semibold">Your plan is empty</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  Send a message on the left to generate a real budget-optimized plan.
                </p>
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Item</TableHead>
                    <TableHead>Qty</TableHead>
                    <TableHead className="text-right">Price</TableHead>
                    <TableHead className="w-[70px]" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {plannedItems.map((item, idx) => (
                    <TableRow key={`${item.id}-${idx}`}>
                      <TableCell className="max-w-[160px] truncate font-medium">
                        {item.name}
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-1">
                          <Button
                            variant="outline"
                            size="icon-xs"
                            onClick={() => updateQty(idx, -1)}
                            disabled={item.quantity <= 1}
                          >
                            <Minus className="size-3" />
                          </Button>
                          <span className="w-5 text-center text-xs font-bold">
                            {item.quantity}
                          </span>
                          <Button
                            variant="outline"
                            size="icon-xs"
                            onClick={() => updateQty(idx, 1)}
                            disabled={item.quantity >= 20}
                          >
                            <Plus className="size-3" />
                          </Button>
                        </div>
                      </TableCell>
                      <TableCell className="text-right font-semibold">
                        {formatINR(item.price * item.quantity)}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="flex justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="icon-xs"
                            title="Swap item"
                            onClick={() => setSwapTargetIndex(idx)}
                          >
                            <ArrowLeftRight className="size-3.5" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-xs"
                            title="Remove"
                            className="text-destructive hover:text-destructive"
                            onClick={() => removeItem(idx)}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}

            <Separator />

            <div className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Items Subtotal</span>
                <span className="font-bold">{formatINR(subtotal)}</span>
              </div>
              {activeRestaurant ? (
                <div className="flex justify-between text-xs text-muted-foreground">
                  <span>Restaurant minimum order</span>
                  <span>{formatINR(activeRestaurant.minimum_order)}</span>
                </div>
              ) : null}
              <p className="text-xs text-muted-foreground">
                Delivery fees are allocated server-side at checkout via{' '}
                <code>GET /api/v1/groups/&#123;id&#125;/charges</code>.
              </p>
            </div>

            <div className="space-y-1.5">
              <Label>Destination Shared Cart</Label>
              <Select value={targetGroupId} onValueChange={setTargetGroupId}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="new">
                    Create a new Shared Cart ({selectedGate || gates[0]?.gate_name || 'Select gate'})
                  </SelectItem>
                  {compatibleGroups.map((g) => (
                    <SelectItem key={g.id} value={g.id}>
                      Join {formatShortId(g.id)} • {g.delivery_gate}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </CardContent>

          <CardFooter>
            <Button
              size="lg"
              className="w-full font-bold"
              disabled={plannedItems.length === 0 || checkoutBusy}
              onClick={handleAddPlannedToCart}
            >
              <ShoppingCart className="size-4" />
              {checkoutBusy ? 'Adding to cart…' : 'Send to Shared Cart & Checkout'}
            </Button>
          </CardFooter>
        </Card>
      </div>

      {/* Swap Item Dialog (from real menu endpoint) */}
      <Dialog open={swapTargetIndex !== null} onOpenChange={(o) => !o && setSwapTargetIndex(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Swap menu item</DialogTitle>
            <DialogDescription>
              Choose a replacement from {activeRestaurant?.name}&apos;s live menu.
            </DialogDescription>
          </DialogHeader>
          <ScrollArea className="max-h-80 pr-2">
            <div className="space-y-2">
              {availableMenu.map((item) => (
                <Card key={item.id} className="shadow-none">
                  <CardContent className="flex items-center justify-between p-3">
                    <div>
                      <p className="text-sm font-semibold">{item.name}</p>
                      <p className="text-xs text-muted-foreground">{formatINR(item.price)}</p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => swapItem(swapTargetIndex, item)}
                    >
                      Swap
                    </Button>
                  </CardContent>
                </Card>
              ))}
            </div>
          </ScrollArea>
        </DialogContent>
      </Dialog>
    </div>
  )
}
