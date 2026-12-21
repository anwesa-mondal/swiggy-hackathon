import { useState } from 'react'
import { AlertCircle, KeyRound, Mail, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { useAuth } from '@/contexts/AuthContext'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'

export function AuthDialog() {
  const {
    authDialogOpen,
    setAuthDialogOpen,
    isSupabaseConfigured,
    signInWithEmail,
    signUpWithEmail,
    signInWithToken,
  } = useAuth()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [jwtInput, setJwtInput] = useState('')
  const [mode, setMode] = useState('signin')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const handleEmailSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (mode === 'signin') {
        await signInWithEmail(email, password)
        toast.success('Signed in successfully')
      } else {
        const res = await signUpWithEmail(email, password)
        if (res?.session) {
          toast.success('Account created and signed in')
        } else {
          toast.info('Account created. Check your email to verify before signing in.')
        }
      }
      setEmail('')
      setPassword('')
    } catch (err) {
      setError(err?.message || 'Authentication failed')
    } finally {
      setBusy(false)
    }
  }

  const handleTokenSubmit = (e) => {
    e.preventDefault()
    setError('')
    const trimmed = jwtInput.trim().replace(/^Bearer\s+/i, '')
    if (!trimmed || trimmed.split('.').length !== 3) {
      setError('Enter a valid Supabase JWT access token (3 dot-separated segments).')
      return
    }
    signInWithToken(trimmed)
    setJwtInput('')
    toast.success('Access token saved')
  }

  return (
    <Dialog open={authDialogOpen} onOpenChange={setAuthDialogOpen}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-xl font-bold">
            <span className="inline-flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheck className="size-4" />
            </span>
            Sign in to Swiggy Campus
          </DialogTitle>
          <DialogDescription>
            Authenticate with Supabase to join shared carts, run Chat to Cart AI planning, track deliveries, and view notifications.
          </DialogDescription>
        </DialogHeader>

        <Tabs defaultValue={isSupabaseConfigured ? 'email' : 'token'} className="w-full">
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="email" className="gap-1.5">
              <Mail className="size-3.5" /> Email
            </TabsTrigger>
            <TabsTrigger value="token" className="gap-1.5">
              <KeyRound className="size-3.5" /> Bearer JWT
            </TabsTrigger>
          </TabsList>

          <TabsContent value="email" className="mt-4 space-y-4">
            {!isSupabaseConfigured ? (
              <Alert>
                <AlertCircle className="size-4" />
                <AlertTitle>Supabase env not configured</AlertTitle>
                <AlertDescription>
                  Set <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> in{' '}
                  <code>frontend/.env</code> for email login, or switch to the Bearer JWT tab.
                </AlertDescription>
              </Alert>
            ) : null}

            <form onSubmit={handleEmailSubmit} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="auth-email">College Email</Label>
                <Input
                  id="auth-email"
                  type="email"
                  placeholder="student@college.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  disabled={!isSupabaseConfigured || busy}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="auth-password">Password</Label>
                <Input
                  id="auth-password"
                  type="password"
                  placeholder="Enter password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  disabled={!isSupabaseConfigured || busy}
                />
              </div>

              {error ? (
                <Alert variant="destructive">
                  <AlertCircle className="size-4" />
                  <AlertDescription>{error}</AlertDescription>
                </Alert>
              ) : null}

              <Button type="submit" className="w-full" disabled={!isSupabaseConfigured || busy}>
                {busy ? 'Please wait…' : mode === 'signin' ? 'Sign In' : 'Create Student Account'}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="w-full"
                onClick={() => {
                  setMode((m) => (m === 'signin' ? 'signup' : 'signin'))
                  setError('')
                }}
              >
                {mode === 'signin' ? 'New student? Create an account' : 'Already have an account? Sign in'}
              </Button>
            </form>
          </TabsContent>

          <TabsContent value="token" className="mt-4 space-y-4">
            <form onSubmit={handleTokenSubmit} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="auth-jwt">Supabase Access Token</Label>
                <Textarea
                  id="auth-jwt"
                  rows={4}
                  placeholder="Paste your Supabase access_token (Bearer prefix optional)"
                  value={jwtInput}
                  onChange={(e) => setJwtInput(e.target.value)}
                  className="font-mono text-xs"
                />
                <p className="text-xs text-muted-foreground">
                  Stored locally in your browser and sent as <code>Authorization: Bearer …</code> to the backend API.
                </p>
              </div>

              {error ? (
                <Alert variant="destructive">
                  <AlertCircle className="size-4" />
                  <AlertDescription>{error}</AlertDescription>
                </Alert>
              ) : null}

              <Button type="submit" className="w-full">
                Use Access Token
              </Button>
            </form>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
