import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '@/contexts/AuthContext'
import { useCatalogue } from '@/hooks/useCatalogue'
import { AppLayout } from '@/components/layout/AppLayout'
import { HomePage } from '@/pages/HomePage'
import { CampusBidsPage } from '@/pages/CampusBidsPage'
import { ChatToCartPage } from '@/pages/ChatToCartPage'
import { SharedCartPage } from '@/pages/SharedCartPage'
import { SharedCartDetailPage } from '@/pages/SharedCartDetailPage'
import { DeliveriesPage } from '@/pages/DeliveriesPage'
import { NotificationsPage } from '@/pages/NotificationsPage'
import { ProfilePage } from '@/pages/ProfilePage'

function AppRoutes() {
  const catalogue = useCatalogue()

  return (
    <AppLayout gates={catalogue.gates}>
      <Routes>
        <Route path="/" element={<HomePage catalogue={catalogue} />} />
        <Route path="/campus-bids" element={<CampusBidsPage catalogue={catalogue} />} />
        <Route path="/chat-to-cart" element={<ChatToCartPage catalogue={catalogue} />} />
        <Route path="/shared-cart" element={<SharedCartPage catalogue={catalogue} />} />
        <Route
          path="/shared-cart/:groupId"
          element={<SharedCartDetailPage catalogue={catalogue} />}
        />
        <Route path="/deliveries" element={<DeliveriesPage />} />
        <Route path="/deliveries/:deliveryId" element={<DeliveriesPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}
