import { Link, NavLink, useNavigate } from 'react-router-dom'
import {
  Bell,
  Flame,
  Gavel,
  LogOut,
  MapPin,
  Menu,
  Sparkles,
  Truck,
  User,
  Users,
} from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/campus-bids', label: 'Campus Bids', icon: Gavel },
  { to: '/chat-to-cart', label: 'Chat to Cart', icon: Sparkles },
  { to: '/shared-cart', label: 'Shared Cart', icon: Users },
  { to: '/deliveries', label: 'Deliveries', icon: Truck },
]

export function SiteHeader({ gates = [] }) {
  const navigate = useNavigate()
  const {
    user,
    profile,
    isAuthenticated,
    setAuthDialogOpen,
    selectedGate,
    setSelectedGate,
    unreadCount,
    health,
    signOut,
  } = useAuth()

  const initials = (profile?.name || user?.email || 'SC')
    .split(/[\s@]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('')

  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/85">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
        {/* Left: Swiggy Brand + Gate Selector */}
        <div className="flex min-w-0 items-center gap-3 sm:gap-5">
          <Link to="/" className="flex shrink-0 items-center gap-2">
            <span className="inline-flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
              <Flame className="size-5 fill-current" />
            </span>
            <span className="flex flex-col leading-none">
              <span className="text-lg font-extrabold tracking-tight text-foreground">
                swiggy
              </span>
              <span className="text-[10px] font-bold tracking-widest text-primary uppercase">
                campus
              </span>
            </span>
          </Link>

          <div className="hidden items-center gap-1.5 md:flex">
            <MapPin className="size-4 shrink-0 text-primary" />
            <Select
              value={selectedGate || undefined}
              onValueChange={setSelectedGate}
              disabled={gates.length === 0}
            >
              <SelectTrigger className="h-9 w-[190px] border-0 bg-muted/60 text-sm font-medium shadow-none focus:ring-1">
                <SelectValue placeholder={gates.length ? 'Select campus gate' : 'Loading gates…'} />
              </SelectTrigger>
              <SelectContent>
                {gates.map((gate) => (
                  <SelectItem key={gate.id} value={gate.gate_name}>
                    {gate.gate_name}
                    <span className="ml-1.5 text-xs text-muted-foreground">
                      ({gate.college_id})
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {/* Center: Desktop Nav */}
        <nav className="hidden items-center gap-1 lg:flex">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold transition-colors',
                  isActive
                    ? 'bg-accent text-accent-foreground'
                    : 'text-foreground/80 hover:bg-muted hover:text-foreground',
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Right: Status, Notifications, Account */}
        <div className="flex items-center gap-2">
          {health ? (
            <Badge
              variant="outline"
              className={cn(
                'hidden gap-1.5 text-[11px] font-medium xl:inline-flex',
                health.ok
                  ? 'border-success/40 bg-success/10 text-success'
                  : 'border-destructive/40 bg-destructive/10 text-destructive',
              )}
            >
              <span
                className={cn(
                  'size-1.5 rounded-full',
                  health.ok ? 'bg-success' : 'bg-destructive',
                )}
              />
              {health.ok ? `${health.service || 'API'} Live` : 'API Offline'}
            </Badge>
          ) : null}

          <Button
            variant="ghost"
            size="icon"
            className="relative"
            aria-label="Notifications"
            onClick={() => navigate('/notifications')}
          >
            <Bell className="size-5" />
            {unreadCount > 0 ? (
              <Badge className="absolute -top-1 -right-1 flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[10px] font-bold">
                {unreadCount > 99 ? '99+' : unreadCount}
              </Badge>
            ) : null}
          </Button>

          {isAuthenticated ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" className="h-9 gap-2 rounded-full pl-1.5 pr-3">
                  <Avatar className="size-6">
                    <AvatarFallback className="bg-primary text-[11px] font-bold text-primary-foreground">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                  <span className="hidden max-w-[120px] truncate text-sm font-semibold sm:inline">
                    {profile?.name || user?.email || 'Student'}
                  </span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel className="flex flex-col">
                  <span className="truncate font-semibold">
                    {profile?.name || 'Complete your profile'}
                  </span>
                  <span className="truncate text-xs font-normal text-muted-foreground">
                    {profile?.college_id || user?.email || user?.id}
                  </span>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => navigate('/profile')}>
                  <User className="mr-2 size-4" /> Student Profile
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => navigate('/notifications')}>
                  <Bell className="mr-2 size-4" /> Notifications
                  {unreadCount > 0 ? (
                    <Badge variant="secondary" className="ml-auto text-[10px]">
                      {unreadCount}
                    </Badge>
                  ) : null}
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => navigate('/shared-cart')}>
                  <Users className="mr-2 size-4" /> Shared Carts
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  className="text-destructive focus:text-destructive"
                  onClick={signOut}
                >
                  <LogOut className="mr-2 size-4" /> Sign Out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : (
            <Button size="sm" className="font-semibold" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          )}

          {/* Mobile Drawer */}
          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu className="size-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-72">
              <SheetHeader>
                <SheetTitle className="flex items-center gap-2">
                  <Flame className="size-5 fill-primary text-primary" />
                  Swiggy Campus
                </SheetTitle>
              </SheetHeader>
              <div className="mt-6 flex flex-col gap-4">
                {gates.length > 0 ? (
                  <div className="space-y-1.5 px-1">
                    <span className="text-xs font-semibold text-muted-foreground">
                      Delivery Gate
                    </span>
                    <Select value={selectedGate || undefined} onValueChange={setSelectedGate}>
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
                ) : null}
                <nav className="flex flex-col gap-1">
                  {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                    <NavLink
                      key={to}
                      to={to}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors',
                          isActive
                            ? 'bg-accent text-accent-foreground'
                            : 'text-foreground/80 hover:bg-muted',
                        )
                      }
                    >
                      <Icon className="size-4" />
                      {label}
                    </NavLink>
                  ))}
                </nav>
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  )
}
