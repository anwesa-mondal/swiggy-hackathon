import { AuthDialog } from '@/components/auth/AuthDialog'
import { SiteFooter } from '@/components/layout/SiteFooter'
import { SiteHeader } from '@/components/layout/SiteHeader'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'

export function AppLayout({ children, gates = [] }) {
  return (
    <TooltipProvider>
      <div className="flex min-h-screen flex-col bg-background text-foreground">
        <SiteHeader gates={gates} />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
          {children}
        </main>
        <SiteFooter />
        <AuthDialog />
        <Toaster theme="light" position="bottom-right" richColors />
      </div>
    </TooltipProvider>
  )
}
