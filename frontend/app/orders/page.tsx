"use client";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useState } from "react";
import { MapPin, ShoppingBag, Users, Utensils } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCampus, useResource, money, type Commitment } from "@/lib/campus";
export default function Orders() {
  const { data } = useCampus();
  const [tab, setTab] = useState("party");
  const sid = useSearchParams().get("session") || "";
  const tracked = useResource<
    { id: string; restaurant: string; status: string }[]
  >(sid ? "/chat-to-cart/sessions/" + sid + "/tracking" : null, 5000);
  const me = useResource<{
    commitments: Commitment[];
    penalties: { source: string; amount: number; settled: string | null }[];
  }>("/campus-bids/me", 5000);
  const paymentHistory = useResource<
    {
      id: string;
      group_order_id: string;
      final_amount: string | number;
      payment_status: string;
    }[]
  >("/students/me/payment-history", 10000);
  const outstandingDues = useResource<
    { id: string; amount: string | number; reason: string | null }[]
  >("/students/me/outstanding-dues", 10000);
  if (!data) return null;
  return (
    <section className="page orders-page">
      <h1 className="sr-only">Orders</h1>
      {(me.error || tracked.error) && (
        <p role="alert">{me.error || tracked.error}</p>
      )}
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="order-tabs">
          <TabsTrigger value="party">Party orders</TabsTrigger>
          <TabsTrigger value="shared">Shared orders</TabsTrigger>
          <TabsTrigger value="bids">Campus bids</TabsTrigger>
        </TabsList>
        <TabsContent value="party" className="order-list">
          {!data.orders.length && (
            <Card className="order-empty">
              <ShoppingBag />
              <h2>No party orders yet</h2>
              <p>Meals you confirm in Chat to Cart appear here.</p>
              <Button asChild variant="outline">
                <Link href="/chat">Plan a meal</Link>
              </Button>
            </Card>
          )}
          {data.orders.map((o) => (
            <Card className="order-card" key={o.id}>
              <header>
                <span className="order-icon">
                  <Utensils />
                </span>
                <div>
                  <h3>{o.bill.groups.map((g) => g.name).join(" + ")}</h3>
                  <p className="meta">
                    {o.bill.groups
                      .flatMap((g) => g.items)
                      .map((i) => i.quantity + " × " + i.name)
                      .join(" · ")}
                  </p>
                </div>
                <strong className="order-total">{money(o.bill.payable)}</strong>
              </header>
              <footer>
                <span className="order-meta">
                  <MapPin size={15} />
                  {data.gates.find((g) => g.id === o.gate)?.gate_name ||
                    "Pickup gate pending"}
                </span>
                <Button
                  variant="outline"
                  onClick={() =>
                    history.replaceState(null, "", "?session=" + o.session)
                  }
                >
                  Track order
                </Button>
              </footer>
              {sid === o.session &&
                tracked.value?.map((t) => (
                  <div className="tracking-row" key={t.id}>
                    <span>
                      {
                        data.restaurants.find((r) => r.id === t.restaurant)
                          ?.name
                      }
                    </span>
                    <Badge variant="secondary">{t.status}</Badge>
                  </div>
                ))}
            </Card>
          ))}
        </TabsContent>
        <TabsContent value="shared" className="order-list">
          {!data.groups.some((g) => g.joined) && (
            <Card className="order-empty">
              <Users />
              <h2>No shared orders yet</h2>
              <Button asChild variant="outline">
                <Link href="/groups">Browse shared carts</Link>
              </Button>
            </Card>
          )}
          {data.groups
            .filter((g) => g.joined)
            .map((g) => (
              <Card className="order-card" key={g.id}>
                <header>
                  <span className="order-icon">
                    <Users />
                  </span>
                  <h3>{g.name}</h3>
                  <Badge className="order-total" variant="secondary">
                    {g.status === "locked" ? "Checkout" : g.status}
                  </Badge>
                </header>
                <footer>
                  <span className="order-meta">
                    <MapPin size={15} />
                    {g.delivery_gate}
                  </span>
                  <Button asChild variant="outline">
                    <Link href={"/groups?id=" + g.id}>View cart</Link>
                  </Button>
                </footer>
              </Card>
            ))}
          {outstandingDues.value && outstandingDues.value.length > 0 && (
            <Card className="order-card">
              <header>
                <h3>Outstanding cancellation dues</h3>
                <Badge variant="secondary">
                  {outstandingDues.value.length} unpaid
                </Badge>
              </header>
              {outstandingDues.value.map((d) => (
                <p className="meta" key={d.id}>
                  {d.reason || "Cancellation due"} · {money(d.amount)}
                </p>
              ))}
            </Card>
          )}
          {paymentHistory.value && paymentHistory.value.length > 0 && (
            <Card className="order-card">
              <header>
                <h3>Payment history</h3>
                <Badge variant="secondary">
                  {paymentHistory.value.length} total
                </Badge>
              </header>
              {paymentHistory.value.map((p) => (
                <div className="between" key={p.id}>
                  <span className="meta">
                    Group {p.group_order_id.slice(0, 8)}… · {p.payment_status}
                  </span>
                  <b>{money(p.final_amount)}</b>
                </div>
              ))}
            </Card>
          )}
        </TabsContent>
        <TabsContent value="bids" className="order-list">
          {!me.value && !me.error && <p role="status">Loading commitments…</p>}
          {me.value && !me.value.commitments.length && (
            <Card className="order-empty">
              <Utensils />
              <h2>No meal commitments yet</h2>
              <Button asChild variant="outline">
                <Link href="/bids">View campus bids</Link>
              </Button>
            </Card>
          )}
          {me.value?.commitments.map((l) => (
            <Card className="order-card" key={l.id}>
              <header>
                <span className="order-icon">
                  <Utensils />
                </span>
                <h3>
                  {l.quantity} {l.quantity === 1 ? "meal" : "meals"}
                </h3>
                <Badge className="order-total" variant="secondary">
                  {l.status}
                </Badge>
              </header>
              <footer>
                <span className="meta">
                  Maximum {money(l.maximum)} per meal
                </span>
                <Button asChild variant="outline">
                  <Link href={"/bids?id=" + l.pool}>View offer</Link>
                </Button>
              </footer>
            </Card>
          ))}
          {me.value?.penalties.map((p) => (
            <p key={p.source}>
              {p.settled ? "Settled" : "Pending"} cancellation fee ·{" "}
              {money(p.amount)}
            </p>
          ))}
        </TabsContent>
      </Tabs>
    </section>
  );
}
