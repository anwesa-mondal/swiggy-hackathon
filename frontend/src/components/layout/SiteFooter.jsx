import { Link } from 'react-router-dom'
import { Flame } from 'lucide-react'
import { Separator } from '@/components/ui/separator'

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t bg-[#02060c] text-white/80">
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <span className="inline-flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <Flame className="size-4 fill-current" />
              </span>
              <span className="text-lg font-extrabold tracking-tight text-white">
                swiggy campus
              </span>
            </div>
            <p className="text-sm leading-relaxed text-white/60">
              Powered by GatePool FastAPI backend. All menus, gates, carts, AI recommendations, and deliveries come live from API endpoints.
            </p>
          </div>

          <div className="space-y-2">
            <h4 className="text-sm font-bold text-white">Campus Features</h4>
            <ul className="space-y-1.5 text-sm text-white/60">
              <li>
                <Link to="/campus-bids" className="hover:text-white">
                  Campus Bids
                </Link>
              </li>
              <li>
                <Link to="/chat-to-cart" className="hover:text-white">
                  Chat to Cart (AI)
                </Link>
              </li>
              <li>
                <Link to="/shared-cart" className="hover:text-white">
                  Shared Cart
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="text-sm font-bold text-white">Orders & Tracking</h4>
            <ul className="space-y-1.5 text-sm text-white/60">
              <li>
                <Link to="/deliveries" className="hover:text-white">
                  Track Delivery & OTP
                </Link>
              </li>
              <li>
                <Link to="/notifications" className="hover:text-white">
                  Notifications
                </Link>
              </li>
              <li>
                <Link to="/profile" className="hover:text-white">
                  Student Profile
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="text-sm font-bold text-white">UI System</h4>
            <p className="text-sm text-white/60">
              Built with official shadcn/ui components styled in Swiggy&apos;s design palette.
            </p>
          </div>
        </div>
        <Separator className="my-6 bg-white/10" />
        <p className="text-xs text-white/45">
          Swiggy Campus • GatePool API Client
        </p>
      </div>
    </footer>
  )
}
