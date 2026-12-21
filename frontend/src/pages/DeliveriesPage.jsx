import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  KeyRound,
  MapPin,
  Navigation,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Truck,
  UserPlus,
} from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import {
  formatDateTime,
  formatINR,
  formatShortId,
  formatStatusLabel,
} from '@/lib/format'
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
import { Separator } from '@/components/ui/separator'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

const DELIVERY_STATUS_OPTIONS = [
  'picked_up',
  'out_for_delivery',
  'arrived_at_gate',
  'completed',
  'cancelled',
  'failed',
]

export function DeliveriesPage() {
  const { deliveryId: paramId } = useParams()
  const navigate = useNavigate()
  const { user, isAuthenticated, setAuthDialogOpen, refreshNotifications } = useAuth()

  const [lookupId, setLookupId] = useState(paramId || '')
  const [delivery, setDelivery] = useState(null)
  const [history, setHistory] = useState([])
  const [location, setLocation] = useState(null)
  const [parcels, setParcels] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  // Driver controls
  const [otpInputs, setOtpInputs] = useState({})
  const [driverDeliveries, setDriverDeliveries] = useState([])
  const [driverError, setDriverError] = useState('')
  const [availableToggle, setAvailableToggle] = useState(true)
  const [latInput, setLatInput] = useState('')
  const [lngInput, setLngInput] = useState('')
  const [rejectNotes, setRejectNotes] = useState('')
  const [statusChoice, setStatusChoice] = useState('picked_up')
  const [statusNotes, setStatusNotes] = useState('')

  // Admin controls
  const [persons, setPersons] = useState([])
  const [adminError, setAdminError] = useState('')
  const [assignDeliveryId, setAssignDeliveryId] = useState('')
  const [assignPersonId, setAssignPersonId] = useState('auto')
  const [chargeDeliveryId, setChargeDeliveryId] = useState('')
  const [chargeFee, setChargeFee] = useState('60')
  const [chargeMethod, setChargeMethod] = useState('proportional')
  const [chargeResult, setChargeResult] = useState(null)

  // Add Delivery Person modal
  const [newPersonOpen, setNewPersonOpen] = useState(false)
  const [newPersonName, setNewPersonName] = useState('')
  const [newPersonPhone, setNewPersonPhone] = useState('')
  const [newPersonCollege, setNewPersonCollege] = useState('')
  const [newPersonUserId, setNewPersonUserId] = useState('')

  const loadDelivery = useCallback(
    async (id) => {
      if (!isAuthenticated || !id) return
      setLoading(true)
      setError(null)
      try {
        const [del, hist, prc] = await Promise.all([
          api.getDelivery(id),
          api.getDeliveryHistory(id).catch(() => []),
          api.listDeliveryParcels(id).catch(() => []),
        ])
        setDelivery(del)
        setAssignDeliveryId(del.id)
        setChargeDeliveryId(del.id)
        setChargeFee(String(del.delivery_fee ?? 60))
        setHistory(Array.isArray(hist) ? hist : [])
        setParcels(Array.isArray(prc) ? prc : [])
        api.getDeliveryLocation(id).then(setLocation).catch(() => setLocation(null))
      } catch (err) {
        setError(err)
        setDelivery(null)
      } finally {
        setLoading(false)
      }
    },
    [isAuthenticated],
  )

  useEffect(() => {
    if (paramId) {
      setLookupId(paramId)
      loadDelivery(paramId)
    }
  }, [paramId, loadDelivery])

  const handleLookup = (e) => {
    e.preventDefault()
    const clean = lookupId.trim()
    if (!clean) return
    navigate(`/deliveries/${encodeURIComponent(clean)}`)
  }

  const handleRegenerateOtp = async (parcelId) => {
    try {
      const res = await api.regenerateParcelCode(delivery.id, parcelId)
      toast.success(res?.message || 'New collection code sent to Notifications')
      await Promise.all([loadDelivery(delivery.id), refreshNotifications()])
    } catch (err) {
      toast.error(err?.message || 'Failed to regenerate OTP')
    }
  }

  const handleVerifyOtp = async (parcelId) => {
    const code = (otpInputs[parcelId] || '').trim()
    if (!code) {
      toast.error('Enter the 6-digit parcel code')
      return
    }
    try {
      await api.verifyParcel(delivery.id, parcelId, code)
      toast.success('Parcel verified and collected!')
      await loadDelivery(delivery.id)
    } catch (err) {
      toast.error(err?.message || 'OTP verification failed')
    }
  }

  const handleAccept = async (id) => {
    try {
      await api.acceptDelivery(id)
      toast.success('Delivery accepted')
      await Promise.all([loadDelivery(id), loadDriverQueue()])
    } catch (err) {
      toast.error(err?.message || 'Could not accept delivery')
    }
  }

  const handleReject = async (id) => {
    try {
      await api.rejectDelivery(id, rejectNotes.trim() || undefined)
      toast.success('Delivery rejected and admin notified')
      setRejectNotes('')
      await Promise.all([loadDelivery(id), loadDriverQueue()])
    } catch (err) {
      toast.error(err?.message || 'Could not reject delivery')
    }
  }

  const handleStatusUpdate = async (e) => {
    e.preventDefault()
    if (!delivery) return
    try {
      await api.updateDeliveryStatus(delivery.id, {
        status: statusChoice,
        notes: statusNotes.trim() || undefined,
      })
      toast.success(`Status updated to ${formatStatusLabel(statusChoice)}`)
      setStatusNotes('')
      await Promise.all([loadDelivery(delivery.id), refreshNotifications()])
    } catch (err) {
      toast.error(err?.message || 'Status transition rejected')
    }
  }

  const handleSendLocation = async (e) => {
    e.preventDefault()
    if (!delivery) return
    const lat = Number(latInput)
    const lng = Number(lngInput)
    if (Number.isNaN(lat) || Number.isNaN(lng)) {
      toast.error('Enter valid latitude and longitude')
      return
    }
    try {
      await api.recordDeliveryLocation(delivery.id, { latitude: lat, longitude: lng })
      toast.success('GPS location updated')
      await loadDelivery(delivery.id)
    } catch (err) {
      toast.error(err?.message || 'Could not update GPS location')
    }
  }

  const handleUseBrowserGps = () => {
    if (!navigator.geolocation) {
      toast.error('Geolocation is not supported by this browser')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatInput(pos.coords.latitude.toFixed(6))
        setLngInput(pos.coords.longitude.toFixed(6))
      },
      () => toast.error('Could not read browser GPS coordinates'),
    )
  }

  const loadDriverQueue = async () => {
    setDriverError('')
    try {
      const list = await api.getMyDeliveries()
      setDriverDeliveries(Array.isArray(list) ? list : [])
    } catch (err) {
      setDriverError(err?.message || 'Not authorized as a delivery partner')
    }
  }

  const toggleAvailability = async (checked) => {
    setAvailableToggle(checked)
    try {
      await api.updateMyAvailability(checked)
      toast.success(`Availability set to ${checked ? 'Online' : 'Offline'}`)
    } catch (err) {
      setAvailableToggle(!checked)
      toast.error(err?.message || 'Could not update availability')
    }
  }

  const loadAdminPersons = async () => {
    setAdminError('')
    try {
      const list = await api.listDeliveryPersons()
      setPersons(Array.isArray(list) ? list : [])
    } catch (err) {
      setAdminError(err?.message || 'Admin privileges required')
    }
  }

  const handleCreatePerson = async (e) => {
    e.preventDefault()
    try {
      await api.createDeliveryPerson({
        name: newPersonName.trim(),
        phone: newPersonPhone.trim(),
        college_id: newPersonCollege.trim(),
        user_id: newPersonUserId.trim() || null,
      })
      toast.success('Delivery partner created')
      setNewPersonOpen(false)
      setNewPersonName('')
      setNewPersonPhone('')
      setNewPersonCollege('')
      setNewPersonUserId('')
      await loadAdminPersons()
    } catch (err) {
      toast.error(err?.message || 'Could not create delivery partner')
    }
  }

  const handleAssignDelivery = async (e) => {
    e.preventDefault()
    if (!assignDeliveryId.trim()) return
    try {
      const res = await api.assignDelivery(assignDeliveryId.trim(), {
        delivery_person_id: assignPersonId === 'auto' ? null : assignPersonId,
      })
      toast.success(`Delivery assigned (${formatStatusLabel(res.status)})`)
      await loadDelivery(assignDeliveryId.trim())
    } catch (err) {
      toast.error(err?.message || 'Assignment failed')
    }
  }

  const handleCalculateCharges = async (e) => {
    e.preventDefault()
    if (!chargeDeliveryId.trim()) return
    try {
      const res = await api.calculateDeliveryCharges(chargeDeliveryId.trim(), {
        total_delivery_fee: Number(chargeFee),
        allocation_method: chargeMethod,
      })
      setChargeResult(res)
      toast.success('Delivery charges allocated')
    } catch (err) {
      toast.error(err?.message || 'Charge calculation failed')
    }
  }

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <Truck className="size-6 text-primary" />
          <h1 className="text-3xl font-extrabold tracking-tight">Deliveries &amp; Parcel OTP</h1>
          <Badge variant="outline" className="border-success/40 bg-success/10 text-success">
            Live • /deliveries
          </Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Complete delivery lifecycle: tracking, GPS updates, parcel OTP verification, partner dispatch, and admin fee allocation.
        </p>
      </div>

      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in required</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span>Delivery endpoints require a Bearer JWT.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      <Tabs defaultValue="track" className="space-y-4">
        <TabsList className="flex flex-wrap">
          <TabsTrigger value="track">Track Delivery</TabsTrigger>
          <TabsTrigger value="driver" onClick={loadDriverQueue}>
            Delivery Partner Console
          </TabsTrigger>
          <TabsTrigger value="admin" onClick={loadAdminPersons}>
            Admin Dispatch Console
          </TabsTrigger>
        </TabsList>

        {/* Track Tab */}
        <TabsContent value="track" className="space-y-4">
          <form onSubmit={handleLookup} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                placeholder="Enter Delivery ID…"
                value={lookupId}
                onChange={(e) => setLookupId(e.target.value)}
                className="pl-9"
              />
            </div>
            <Button type="submit" disabled={!lookupId.trim() || loading}>
              {loading ? 'Loading…' : 'Track'}
            </Button>
            {delivery ? (
              <Button
                type="button"
                variant="outline"
                size="icon"
                onClick={() => loadDelivery(delivery.id)}
              >
                <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
              </Button>
            ) : null}
          </form>

          {error ? (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertTitle>Could not load delivery</AlertTitle>
              <AlertDescription>{error.message}</AlertDescription>
            </Alert>
          ) : null}

          {delivery ? (
            <div className="grid gap-4 lg:grid-cols-12">
              <Card className="lg:col-span-7">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-xl font-bold">
                        {delivery.pickup_location} → {delivery.delivery_gate}
                      </CardTitle>
                      <CardDescription className="font-mono text-xs">
                        Delivery {delivery.id} • Fee {formatINR(delivery.delivery_fee)}
                      </CardDescription>
                    </div>
                    <Badge>{formatStatusLabel(delivery.status)}</Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {location ? (
                    <div className="flex items-center justify-between rounded-lg bg-accent px-4 py-3 text-sm">
                      <span className="flex items-center gap-2 font-semibold text-accent-foreground">
                        <MapPin className="size-4" /> Latest GPS Coordinates
                      </span>
                      <span className="font-mono text-xs">
                        {Number(location.latitude).toFixed(5)}, {Number(location.longitude).toFixed(5)}
                      </span>
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      No GPS coordinates recorded yet for this delivery.
                    </p>
                  )}

                  {/* Quick Accept / Reject & Status Update */}
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Button size="sm" variant="outline" onClick={() => handleAccept(delivery.id)}>
                      Accept Assignment
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="text-destructive hover:text-destructive"
                      onClick={() => handleReject(delivery.id)}
                    >
                      Reject Assignment
                    </Button>
                  </div>

                  <form onSubmit={handleStatusUpdate} className="flex flex-wrap gap-2 rounded-lg bg-muted/50 p-3">
                    <Select value={statusChoice} onValueChange={setStatusChoice}>
                      <SelectTrigger className="w-44 bg-background">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {DELIVERY_STATUS_OPTIONS.map((st) => (
                          <SelectItem key={st} value={st}>
                            {formatStatusLabel(st)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <Input
                      placeholder="Notes (optional)"
                      value={statusNotes}
                      onChange={(e) => setStatusNotes(e.target.value)}
                      className="flex-1 bg-background"
                    />
                    <Button type="submit" size="sm">
                      Update Status
                    </Button>
                  </form>

                  <form onSubmit={handleSendLocation} className="flex flex-wrap items-end gap-2 rounded-lg border p-3">
                    <div className="flex-1 space-y-1">
                      <Label className="text-xs">Latitude</Label>
                      <Input
                        placeholder="e.g. 12.9716"
                        value={latInput}
                        onChange={(e) => setLatInput(e.target.value)}
                      />
                    </div>
                    <div className="flex-1 space-y-1">
                      <Label className="text-xs">Longitude</Label>
                      <Input
                        placeholder="e.g. 77.5946"
                        value={lngInput}
                        onChange={(e) => setLngInput(e.target.value)}
                      />
                    </div>
                    <Button type="button" size="sm" variant="outline" onClick={handleUseBrowserGps}>
                      <Navigation className="size-3.5" /> GPS
                    </Button>
                    <Button type="submit" size="sm">
                      Send
                    </Button>
                  </form>

                  <Separator />

                  <div className="space-y-2">
                    <h3 className="text-sm font-bold">Status History</h3>
                    {history.length === 0 ? (
                      <p className="text-sm text-muted-foreground">No history events yet.</p>
                    ) : (
                      <div className="space-y-2">
                        {history.map((h) => (
                          <div
                            key={h.id}
                            className="flex items-start justify-between rounded-lg border px-3 py-2 text-sm"
                          >
                            <div>
                              <p className="font-semibold">{formatStatusLabel(h.new_status)}</p>
                              {h.notes ? (
                                <p className="text-xs text-muted-foreground">{h.notes}</p>
                              ) : null}
                            </div>
                            <span className="text-xs text-muted-foreground">
                              {formatDateTime(h.timestamp)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>

              <Card className="lg:col-span-5">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-lg font-bold">
                    <KeyRound className="size-4 text-primary" /> Parcel Collection OTPs
                  </CardTitle>
                  <CardDescription>
                    Students find their 6-digit OTP inside Notifications. Partners verify it at the gate.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {parcels.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No parcels found for this delivery.</p>
                  ) : (
                    parcels.map((p) => {
                      const isMine = String(p.student_id) === String(user?.id)
                      const collected = p.collection_status === 'collected'
                      return (
                        <Card key={p.id} className="shadow-none">
                          <CardContent className="space-y-2.5 p-3.5">
                            <div className="flex items-center justify-between">
                              <span className="font-mono text-xs font-semibold">
                                {isMine ? 'Your Parcel' : formatShortId(p.student_id)}
                              </span>
                              <Badge
                                variant={collected ? 'outline' : 'secondary'}
                                className={collected ? 'border-success/40 bg-success/10 text-success' : ''}
                              >
                                {collected ? (
                                  <span className="inline-flex items-center gap-1">
                                    <CheckCircle2 className="size-3" /> Collected
                                  </span>
                                ) : (
                                  'Pending'
                                )}
                              </Badge>
                            </div>
                            {!collected ? (
                              <div className="space-y-2">
                                {isMine ? (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    className="w-full"
                                    onClick={() => handleRegenerateOtp(p.id)}
                                  >
                                    Regenerate My OTP
                                  </Button>
                                ) : null}
                                <div className="flex gap-2">
                                  <Input
                                    placeholder="6-digit OTP"
                                    value={otpInputs[p.id] || ''}
                                    onChange={(e) =>
                                      setOtpInputs((prev) => ({
                                        ...prev,
                                        [p.id]: e.target.value,
                                      }))
                                    }
                                    className="h-8 text-xs"
                                  />
                                  <Button
                                    size="sm"
                                    className="h-8"
                                    onClick={() => handleVerifyOtp(p.id)}
                                  >
                                    Verify
                                  </Button>
                                </div>
                              </div>
                            ) : null}
                          </CardContent>
                        </Card>
                      )
                    })
                  )}
                </CardContent>
              </Card>
            </div>
          ) : null}
        </TabsContent>

        {/* Driver Console */}
        <TabsContent value="driver" className="space-y-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Assigned Deliveries</CardTitle>
                <CardDescription>
                  Calls <code>GET /api/v1/delivery-persons/me/deliveries</code> (delivery partner role required).
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Label htmlFor="driver-online" className="text-xs font-semibold">
                  Available
                </Label>
                <Switch
                  id="driver-online"
                  checked={availableToggle}
                  onCheckedChange={toggleAvailability}
                />
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              {driverError ? (
                <Alert variant="destructive">
                  <AlertCircle className="size-4" />
                  <AlertDescription>{driverError}</AlertDescription>
                </Alert>
              ) : driverDeliveries.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  No assigned deliveries found.
                </p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Delivery</TableHead>
                      <TableHead>Route</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="text-right">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {driverDeliveries.map((d) => (
                      <TableRow key={d.id}>
                        <TableCell className="font-mono text-xs">{formatShortId(d.id)}</TableCell>
                        <TableCell>
                          {d.pickup_location} → {d.delivery_gate}
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">{formatStatusLabel(d.status)}</Badge>
                        </TableCell>
                        <TableCell className="text-right">
                          <div className="flex justify-end gap-1.5">
                            {d.status === 'assigned' ? (
                              <>
                                <Button size="xs" onClick={() => handleAccept(d.id)}>
                                  Accept
                                </Button>
                                <Button
                                  size="xs"
                                  variant="destructive"
                                  onClick={() => handleReject(d.id)}
                                >
                                  Reject
                                </Button>
                              </>
                            ) : null}
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => navigate(`/deliveries/${encodeURIComponent(d.id)}`)}
                            >
                              Open
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Admin Console */}
        <TabsContent value="admin" className="space-y-4">
          {adminError ? (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertDescription>{adminError}</AlertDescription>
            </Alert>
          ) : null}

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <ShieldCheck className="size-5 text-primary" /> Delivery Partners
                  </CardTitle>
                  <CardDescription>
                    <code>GET / POST /api/v1/delivery-persons</code>
                  </CardDescription>
                </div>
                <Dialog open={newPersonOpen} onOpenChange={setNewPersonOpen}>
                  <DialogTrigger asChild>
                    <Button size="sm">
                      <Plus className="size-4" /> Add Partner
                    </Button>
                  </DialogTrigger>
                  <DialogContent>
                    <DialogHeader>
                      <DialogTitle className="flex items-center gap-2">
                        <UserPlus className="size-5 text-primary" /> Register Delivery Partner
                      </DialogTitle>
                      <DialogDescription>
                        Requires admin privileges (<code>ADMIN_USER_IDS</code>).
                      </DialogDescription>
                    </DialogHeader>
                    <form onSubmit={handleCreatePerson} className="space-y-3">
                      <div className="space-y-1">
                        <Label>Name</Label>
                        <Input
                          value={newPersonName}
                          onChange={(e) => setNewPersonName(e.target.value)}
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label>Phone</Label>
                        <Input
                          value={newPersonPhone}
                          onChange={(e) => setNewPersonPhone(e.target.value)}
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label>College ID</Label>
                        <Input
                          placeholder="e.g. campus-01"
                          value={newPersonCollege}
                          onChange={(e) => setNewPersonCollege(e.target.value)}
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label>Supabase Auth User ID (optional)</Label>
                        <Input
                          value={newPersonUserId}
                          onChange={(e) => setNewPersonUserId(e.target.value)}
                        />
                      </div>
                      <DialogFooter>
                        <Button type="submit">Create Partner</Button>
                      </DialogFooter>
                    </form>
                  </DialogContent>
                </Dialog>
              </CardHeader>
              <CardContent>
                {persons.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No delivery partners returned.
                  </p>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Name</TableHead>
                        <TableHead>College</TableHead>
                        <TableHead>Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {persons.map((p) => (
                        <TableRow key={p.id}>
                          <TableCell className="font-medium">{p.name}</TableCell>
                          <TableCell className="text-xs">{p.college_id}</TableCell>
                          <TableCell>
                            <Badge variant={p.is_available ? 'default' : 'secondary'}>
                              {p.is_available ? 'Available' : 'Offline'}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>

            <div className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">Assign Delivery</CardTitle>
                  <CardDescription>
                    <code>POST /api/v1/deliveries/&#123;id&#125;/assign</code>
                  </CardDescription>
                </CardHeader>
                <form onSubmit={handleAssignDelivery}>
                  <CardContent className="space-y-3">
                    <div className="space-y-1">
                      <Label>Delivery ID</Label>
                      <Input
                        value={assignDeliveryId}
                        onChange={(e) => setAssignDeliveryId(e.target.value)}
                        placeholder="Delivery UUID"
                        required
                      />
                    </div>
                    <div className="space-y-1">
                      <Label>Partner</Label>
                      <Select value={assignPersonId} onValueChange={setAssignPersonId}>
                        <SelectTrigger className="w-full">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="auto">Auto-assign best available</SelectItem>
                          {persons.map((p) => (
                            <SelectItem key={p.id} value={p.id}>
                              {p.name} ({p.college_id})
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </CardContent>
                  <CardFooter>
                    <Button type="submit" className="w-full">
                      Assign Delivery
                    </Button>
                  </CardFooter>
                </form>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <Calculator className="size-4 text-primary" /> Calculate &amp; Split Delivery Charges
                  </CardTitle>
                  <CardDescription>
                    <code>POST /api/v1/deliveries/&#123;id&#125;/charges/calculate</code>
                  </CardDescription>
                </CardHeader>
                <form onSubmit={handleCalculateCharges}>
                  <CardContent className="space-y-3">
                    <div className="space-y-1">
                      <Label>Delivery ID</Label>
                      <Input
                        value={chargeDeliveryId}
                        onChange={(e) => setChargeDeliveryId(e.target.value)}
                        placeholder="Delivery UUID"
                        required
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <Label>Total Fee (₹)</Label>
                        <Input
                          type="number"
                          min={0}
                          step="0.01"
                          value={chargeFee}
                          onChange={(e) => setChargeFee(e.target.value)}
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label>Method</Label>
                        <Select value={chargeMethod} onValueChange={setChargeMethod}>
                          <SelectTrigger className="w-full">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="proportional">Proportional</SelectItem>
                            <SelectItem value="equal">Equal</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                    {chargeResult ? (
                      <pre className="max-h-40 overflow-auto rounded-lg bg-muted p-2.5 text-[11px]">
                        {JSON.stringify(chargeResult, null, 2)}
                      </pre>
                    ) : null}
                  </CardContent>
                  <CardFooter>
                    <Button type="submit" className="w-full">
                      Calculate Charges
                    </Button>
                  </CardFooter>
                </form>
              </Card>
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}
