import { useEffect, useState } from 'react'
import { AlertCircle, Save, ShieldAlert, User } from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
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
import { Label } from '@/components/ui/label'

export function ProfilePage() {
  const { user, profile, isAuthenticated, setAuthDialogOpen, refreshProfile } = useAuth()

  const [name, setName] = useState('')
  const [collegeId, setCollegeId] = useState('')
  const [hostel, setHostel] = useState('')
  const [saving, setSaving] = useState(false)
  const [penalties, setPenalties] = useState(null)
  const [penaltyErr, setPenaltyErr] = useState(null)

  useEffect(() => {
    setName(profile?.name || '')
    setCollegeId(profile?.college_id || '')
    setHostel(profile?.hostel || '')
  }, [profile])

  useEffect(() => {
    if (!isAuthenticated) {
      setPenalties(null)
      setPenaltyErr(null)
      return
    }
    api
      .getMyPenalties()
      .then((data) => {
        setPenalties(data)
        setPenaltyErr(null)
      })
      .catch((err) => setPenaltyErr(err))
  }, [isAuthenticated])

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.upsertMyProfile({
        name: name.trim(),
        college_id: collegeId.trim(),
        hostel: hostel.trim() || null,
      })
      await refreshProfile()
      toast.success('Student profile saved')
    } catch (err) {
      toast.error(err?.message || 'Failed to save profile')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <User className="size-6 text-primary" />
          <h1 className="text-3xl font-extrabold tracking-tight">Student Profile</h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Managed via <code>GET / PUT /api/v1/students/me</code>.
        </p>
      </div>

      {!isAuthenticated ? (
        <Alert>
          <AlertCircle className="size-4" />
          <AlertTitle>Sign in required</AlertTitle>
          <AlertDescription className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span>Sign in to view or edit your student profile.</span>
            <Button size="sm" onClick={() => setAuthDialogOpen(true)}>
              Sign In
            </Button>
          </AlertDescription>
        </Alert>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Campus Identity</CardTitle>
              <CardDescription className="font-mono text-xs">
                Auth User ID: {user?.id}
              </CardDescription>
            </CardHeader>
            <form onSubmit={handleSave}>
              <CardContent className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="prof-name">Full Name</Label>
                  <Input
                    id="prof-name"
                    placeholder="Your name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-college">College ID</Label>
                  <Input
                    id="prof-college"
                    placeholder="e.g. campus-01"
                    value={collegeId}
                    onChange={(e) => setCollegeId(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-hostel">Hostel / Block (optional)</Label>
                  <Input
                    id="prof-hostel"
                    placeholder="e.g. Block A"
                    value={hostel}
                    onChange={(e) => setHostel(e.target.value)}
                  />
                </div>
              </CardContent>
              <CardFooter>
                <Button type="submit" disabled={saving}>
                  <Save className="size-4" /> {saving ? 'Saving…' : 'Save Profile'}
                </Button>
              </CardFooter>
            </form>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <ShieldAlert className="size-5 text-primary" /> Shared Cart Penalty Ledger
              </CardTitle>
              <CardDescription>
                Pending backoff charges added to your next order if a Shared Cart payment window expires.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {penaltyErr ? (
                <Alert variant={penaltyErr.isNotImplemented ? 'default' : 'destructive'}>
                  <AlertCircle className="size-4" />
                  <AlertDescription>
                    {penaltyErr.isNotImplemented
                      ? 'Backend endpoint GET /api/v1/students/me/penalties is not deployed yet. No fake penalty balance is shown.'
                      : penaltyErr.message}
                  </AlertDescription>
                </Alert>
              ) : penalties ? (
                <pre className="rounded-lg bg-muted p-3 text-xs">{JSON.stringify(penalties, null, 2)}</pre>
              ) : (
                <p className="text-sm text-muted-foreground">Loading penalty ledger…</p>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}
