import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  Gavel,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
  Store,
  Users,
  UtensilsCrossed,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { formatINR } from '@/lib/format'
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
import { Input } from '@/components/ui/input'
import { Separator } from '@/components/ui/separator'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'

const FEATURES = [
  {
    to: '/campus-bids',
    icon: Gavel,
    eyebrow: 'Feature 1',
    title: 'Campus Bids',
    description:
      'Pool student food preferences, budget & delivery window so nearby restaurants compete with bulk discounts as more students join.',
    cta: 'Explore Campus Bids',
    accent: 'bg-orange-50 text-primary',
  },
  {
    to: '/chat-to-cart',
    icon: Sparkles,
    eyebrow: 'Feature 2',
    title: 'Chat to Cart',
    description:
      'Describe your meal or party in plain English and get budget-optimized recommendations straight from live restaurant menus.',
    cta: 'Plan with AI',
    accent: 'bg-emerald-50 text-success',
  },
  {
    to: '/shared-cart',
    icon: Users,
    eyebrow: 'Feature 3',
    title: 'Shared Cart',
    description:
      'Start a group cart for your campus gate, invite college partners, split delivery charges automatically, and collect with OTP.',
    cta: 'Open Shared Carts',
    accent: 'bg-amber-50 text-amber-700',
  },
]

export function HomePage({ catalogue }) {
  const navigate = useNavigate()
  const { selectedGate, setSelectedGate } = useAuth()
  const { restaurants, gates, loading, error, refresh, loadMenu } = catalogue

  const [query, setQuery] = useState('')
  const [activeRestaurant, setActiveRestaurant] = useState(null)
  const [menuItems, setMenuItems] = useState([])
  const [menuLoading, setMenuLoading] = useState(false)

  const filteredRestaurants = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return restaurants
    return restaurants.filter(
      (r) => r.name?.toLowerCase().includes(q) || r.location?.toLowerCase().includes(q),
    )
  }, [restaurants, query])

  const openMenu = async (restaurant) => {
    setActiveRestaurant(restaurant)
    setMenuItems([])
    setMenuLoading(true)
    try {
      const items = await loadMenu(restaurant.id)
      setMenuItems(items)
    } catch (err) {
      toast.error(err?.message || 'Failed to load menu')
    } finally {
      setMenuLoading(false)
    }
  }

  return (
    <div className="space-y-10">
      {/* Hero Banner — Swiggy Orange Style */}
      <section className="overflow-hidden rounded-2xl bg-primary px-6 py-10 text-primary-foreground shadow-sm sm:px-10 sm:py-12">
        <div className="grid items-center gap-8 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-7">
            <Badge className="bg-white/20 text-white hover:bg-white/25">
              Swiggy Campus • GatePool
            </Badge>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl lg:text-5xl">
              Order smarter with your campus.
            </h1>
            <p className="max-w-xl text-base text-white/90 sm:text-lg">
              Pool bulk restaurant bids, plan party carts with AI within budget, and split delivery charges across hostel mates — all delivered to your gate.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Button
                size="lg"
                variant="secondary"
                className="font-bold text-primary hover:bg-white"
                onClick={() => navigate('/chat-to-cart')}
              >
                <Sparkles className="size-4" /> Try Chat to Cart
              </Button>
              <Button
                size="lg"
                variant="outline"
                className="border-white/50 bg-white/10 font-bold text-white hover:bg-white/20 hover:text-white"
                onClick={() => navigate('/shared-cart')}
              >
                <Users className="size-4" /> Start Shared Cart
              </Button>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:col-span-5 lg:grid-cols-1">
            <Card className="border-white/20 bg-white/10 text-white shadow-none backdrop-blur">
              <CardHeader className="pb-2">
                <CardDescription className="text-white/80">
                  Live Campus Catalogue
                </CardDescription>
                <CardTitle className="text-2xl font-extrabold">
                  {loading ? '—' : `${restaurants.length} Restaurants`}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-white/85">
                {loading
                  ? 'Loading campus gates…'
                  : `${gates.length} active delivery gate${gates.length === 1 ? '' : 's'}${selectedGate ? ` • Selected: ${selectedGate}` : ''}`}
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      {/* 3 Campus Feature Cards */}
      <section className="space-y-4">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight">
            Three ways students save on Swiggy
          </h2>
          <p className="text-sm text-muted-foreground">
            Choose a campus ordering mode to get started.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {FEATURES.map(({ to, icon: Icon, eyebrow, title, description, cta, accent }) => (
            <Card
              key={to}
              className="flex flex-col transition-shadow hover:shadow-md"
            >
              <CardHeader className="space-y-3">
                <div className="flex items-center justify-between">
                  <span
                    className={`inline-flex size-11 items-center justify-center rounded-xl ${accent}`}
                  >
                    <Icon className="size-5" />
                  </span>
                  <Badge variant="outline" className="text-xs font-semibold">
                    {eyebrow}
                  </Badge>
                </div>
                <div>
                  <CardTitle className="text-xl font-bold">{title}</CardTitle>
                  <CardDescription className="mt-1.5 leading-relaxed">
                    {description}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardFooter className="mt-auto pt-0">
                <Button className="w-full justify-between font-semibold" onClick={() => navigate(to)}>
                  {cta}
                  <ArrowRight className="size-4" />
                </Button>
              </CardFooter>
            </Card>
          ))}
        </div>
      </section>

      {/* Live Campus Gates */}
      {gates.length > 0 ? (
        <section className="space-y-3">
          <div className="flex items-center gap-2">
            <MapPin className="size-4 text-primary" />
            <h2 className="text-lg font-bold">Campus Delivery Gates</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {gates.map((gate) => {
              const active = selectedGate === gate.gate_name
              return (
                <Button
                  key={gate.id}
                  variant={active ? 'default' : 'outline'}
                  size="sm"
                  className="rounded-full"
                  onClick={() => setSelectedGate(gate.gate_name)}
                >
                  <MapPin className="size-3.5" />
                  {gate.gate_name}
                  <span className={active ? 'opacity-85' : 'text-muted-foreground'}>
                    • {gate.college_id}
                  </span>
                </Button>
              )
            })}
          </div>
        </section>
      ) : null}

      {/* Live Restaurants Grid */}
      <section className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-2xl font-extrabold tracking-tight">
              Restaurants delivering to campus
            </h2>
            <p className="text-sm text-muted-foreground">
              Loaded directly from <code>GET /api/v1/restaurants</code>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                placeholder="Search restaurants or area…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="pl-9"
              />
            </div>
            <Button variant="outline" size="icon" onClick={refresh} aria-label="Refresh restaurants">
              <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
            </Button>
          </div>
        </div>

        {error ? (
          <Alert variant="destructive">
            <AlertCircle className="size-4" />
            <AlertTitle>Unable to load restaurants</AlertTitle>
            <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <span>{error.message}</span>
              <Button variant="outline" size="sm" onClick={refresh}>
                Retry
              </Button>
            </AlertDescription>
          </Alert>
        ) : loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Card key={i}>
                <CardHeader>
                  <Skeleton className="h-32 w-full rounded-lg" />
                  <Skeleton className="mt-3 h-5 w-2/3" />
                  <Skeleton className="h-4 w-1/2" />
                </CardHeader>
              </Card>
            ))}
          </div>
        ) : filteredRestaurants.length === 0 ? (
          <Card>
            <CardContent className="flex flex-col items-center justify-center py-12 text-center">
              <Store className="mb-3 size-10 text-muted-foreground/60" />
              <p className="font-semibold">No restaurants found</p>
              <p className="mt-1 text-sm text-muted-foreground">
                {query
                  ? 'Try clearing your search filter.'
                  : 'No restaurants returned from the backend database yet.'}
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filteredRestaurants.map((restaurant) => (
              <Card
                key={restaurant.id}
                className="group overflow-hidden transition-shadow hover:shadow-md"
              >
                <div className="flex h-36 items-center justify-center bg-accent/70">
                  <div className="flex flex-col items-center gap-2 text-accent-foreground">
                    <UtensilsCrossed className="size-10 opacity-75 transition-transform group-hover:scale-110" />
                    <Badge variant="secondary" className="font-semibold">
                      Min order {formatINR(restaurant.minimum_order)}
                    </Badge>
                  </div>
                </div>
                <CardHeader className="pb-2">
                  <CardTitle className="truncate text-lg font-bold">
                    {restaurant.name}
                  </CardTitle>
                  <CardDescription className="flex items-center gap-1.5">
                    <MapPin className="size-3.5 shrink-0 text-primary" />
                    <span className="truncate">{restaurant.location}</span>
                  </CardDescription>
                </CardHeader>
                <CardFooter className="flex gap-2 pt-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="flex-1"
                    onClick={() => openMenu(restaurant)}
                  >
                    View Menu
                  </Button>
                  <Button
                    size="sm"
                    className="flex-1"
                    onClick={() => navigate(`/chat-to-cart?restaurant=${encodeURIComponent(restaurant.id)}`)}
                  >
                    <Sparkles className="size-3.5" /> AI Plan
                  </Button>
                </CardFooter>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* Live Menu Preview Sheet */}
      <Sheet open={Boolean(activeRestaurant)} onOpenChange={(open) => !open && setActiveRestaurant(null)}>
        <SheetContent className="flex w-full flex-col sm:max-w-lg">
          <SheetHeader>
            <SheetTitle className="text-xl font-extrabold">
              {activeRestaurant?.name}
            </SheetTitle>
            <SheetDescription>
              {activeRestaurant?.location} • Minimum order{' '}
              {formatINR(activeRestaurant?.minimum_order)}
            </SheetDescription>
          </SheetHeader>

          <Separator className="my-4" />

          <div className="flex-1 space-y-3 overflow-y-auto pr-1">
            {menuLoading ? (
              [1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-16 w-full rounded-lg" />)
            ) : menuItems.length === 0 ? (
              <p className="py-10 text-center text-sm text-muted-foreground">
                No menu items available for this restaurant.
              </p>
            ) : (
              menuItems.map((item) => (
                <Card key={item.id} className="shadow-none">
                  <CardContent className="flex items-center justify-between p-3.5">
                    <div className="min-w-0 pr-3">
                      <p className="truncate font-semibold">{item.name}</p>
                      <p className="text-sm font-bold text-foreground/85">
                        {formatINR(item.price)}
                      </p>
                    </div>
                    <Badge
                      variant={item.available ? 'outline' : 'secondary'}
                      className={
                        item.available
                          ? 'border-success/40 bg-success/10 text-success'
                          : 'text-muted-foreground'
                      }
                    >
                      {item.available ? 'Available' : 'Unavailable'}
                    </Badge>
                  </CardContent>
                </Card>
              ))
            )}
          </div>

          <Separator className="my-4" />

          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="outline"
              onClick={() => {
                const id = activeRestaurant?.id
                setActiveRestaurant(null)
                navigate(`/chat-to-cart?restaurant=${encodeURIComponent(id)}`)
              }}
            >
              <Sparkles className="size-4" /> Chat to Cart
            </Button>
            <Button
              onClick={() => {
                const id = activeRestaurant?.id
                setActiveRestaurant(null)
                navigate(`/shared-cart?restaurant=${encodeURIComponent(id)}`)
              }}
            >
              <Users className="size-4" /> Start Shared Cart
            </Button>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
