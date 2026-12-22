"use client";
import { useSearchParams } from "next/navigation";
import { useState, useEffect } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { Clock3, Users, MapPin } from "lucide-react";
import type { Group } from "@/lib/campus";
import { Progress } from "@/components/ui/progress";
import { useCampus, useResource, useAction, money, when } from "@/lib/campus";
interface Summary {
  total_amount: number;
  minimum_order: number;
  meets_minimum_order: boolean;
  contributions: {
    student_id: string;
    amount: number;
    payment_status: string;
  }[];
}
export default function Groups() {
  const { data, api, reload } = useCampus();
  const id = useSearchParams().get("id") || "";
  const [notice, say] = useState("");
  const action = useAction();
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const live = useResource<Group[]>("/campus/groups", 2500);
  const groups = live.value ?? data?.groups ?? [];
  const remaining = (time: string) => {
    const seconds = Math.max(0, Math.ceil((Date.parse(time) - now) / 1000));
    return (
      Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0")
    );
  };
  const group = groups.find((g) => g.id === id);
  const base = "/groups/" + id;
  const bill = useResource<Summary>(
    group?.joined && group.status === "open" ? base + "/summary" : null,
    5000,
  );
  const cart = useResource<
    { id: string; menu_item_id: string; quantity: number; student_id: string }[]
  >(group?.joined ? "/cart/" + id : null, 5000);
  const ordered = group?.status === "ordered" || group?.status === "delivered";
  const charge = useResource<{
    total_delivery_fee: number;
    allocation_method: string;
    breakdown: {
      student_id: string;
      food_subtotal: number;
      delivery_fee_share: number;
      total_contribution: number;
    }[];
  }>(group?.joined && ordered ? base + "/charges" : null);
  const payment = useResource<{
    paid: boolean;
    all_paid: boolean;
    food_subtotal: number;
    delivery_charge: number;
    platform_fee: number;
    gst: number;
    total: number;
    contribution: number;
    fees: { amount: number }[];
  }>(
    group?.joined && (ordered || group.status === "locked")
      ? base + "/payment"
      : null,
    4000,
  );
  const delivery = useResource<{
    id: string;
    status: string;
    pickup_location: string;
    delivery_gate: string;
    delivery_fee: number;
  }>(group?.joined && ordered ? base + "/delivery" : null, 10000);
  const deliveryHistory = useResource<
    { id: string; new_status: string; notes: string | null; timestamp: string | null }[]
  >(
    group?.joined && ordered && delivery.value?.id
      ? "/deliveries/" + delivery.value.id + "/history"
      : null,
    10000,
  );
  const liveLocation = useResource<{
    latitude: number;
    longitude: number;
    recorded_at: string | null;
  }>(
    group?.joined && ordered && delivery.value?.id
      ? "/deliveries/" + delivery.value.id + "/location"
      : null,
    10000,
  );
  const parcels = useResource<
    { id: string; student_id: string; collection_status: string }[]
  >(
    group?.joined && ordered && delivery.value?.id
      ? "/deliveries/" + delivery.value.id + "/parcels"
      : null,
    10000,
  );
  const notifications = useResource<
    {
      id: string;
      type: string;
      group_order_id: string | null;
      message: string;
    }[]
  >(group?.joined && ordered ? "/notifications" : null, 10000);
  const myParcel = parcels.value?.find((p) => p.student_id === data?.account);
  const myOtpNotification = notifications.value?.find(
    (n) => n.type === "parcel_otp" && n.group_order_id === id,
  );
  async function refresh() {
    await Promise.all([bill.load(), cart.load()]);
  }
  if (!data) return null;
  if (!group) {
    const active = groups.filter(
      (g) => g.status === "open" && Date.parse(g.deadline) > now,
    );
    const mine = groups.filter((g) => g.joined && !active.includes(g));
    return (
      <section className="page">
        <header className="between flex-wrap gap-3">
          <div>
            <h1>Active carts</h1>
            <p>Choose a restaurant and pickup gate at {data.college}.</p>
          </div>
          <Button asChild variant="outline">
            <Link href="/">Start a cart</Link>
          </Button>
        </header>
        {live.error && <p role="alert">{live.error}</p>}
        {id && live.value && <p>This cart is unavailable at your campus.</p>}
        {!active.length && (
          <p>No open carts yet. Start one from a restaurant menu.</p>
        )}
        {[active, mine].map(
          (list, index) =>
            list.length > 0 && (
              <div className="stack" key={index}>
                {index === 1 && <h2>Your checkouts and past carts</h2>}
                {list.map((g) => {
                  const restaurant = data.restaurants.find(
                    (r) => r.id === g.restaurant_id,
                  );
                  return (
                    <Card className="panel" key={g.id}>
                      <div className="flex flex-wrap items-center gap-4">
                        {restaurant?.image && (
                          <img
                            className="size-20 rounded-xl object-cover"
                            src={restaurant.image}
                            alt=""
                          />
                        )}
                        <div className="flex-1 min-w-44 space-y-1">
                          <h3>{g.name}</h3>
                          <p className="flex items-center gap-2">
                            <MapPin size={16} />
                            {g.delivery_gate}
                          </p>
                          <small className="flex items-center gap-2">
                            <Users size={16} />
                            {g.members}{" "}
                            {g.members === 1 ? "student" : "students"}{" "}
                            {g.creator_id === data.account
                              ? " · You’re the admin"
                              : g.joined
                                ? " · Joined"
                                : ""}
                          </small>
                        </div>
                        <Badge
                          variant="secondary"
                          className="tabular-nums gap-2 px-3 py-2"
                        >
                          <Clock3 size={16} />
                          {index === 0
                            ? remaining(g.deadline) + " left"
                            : g.status === "locked" && g.pay_until
                              ? "Checkout · " + remaining(g.pay_until)
                              : g.reason || g.status}
                        </Badge>
                        <Button
                          asChild
                          variant={g.joined ? "outline" : "default"}
                        >
                          <Link href={"/groups?id=" + g.id}>
                            {g.status === "locked"
                              ? "View checkout"
                              : g.joined
                                ? "View cart"
                                : "Choose cart"}
                          </Link>
                        </Button>
                      </div>
                    </Card>
                  );
                })}
              </div>
            ),
        )}
      </section>
    );
  }
  const open = group.status === "open" && Date.parse(group.deadline) > now;
  return (
    <section className="page">
      <header>
        <Link href="/groups">← Active carts</Link>
        <h1>{group.name}</h1>
        <p>
          {group.delivery_gate} · {group.members}{" "}
          {group.members === 1 ? "student" : "students"}{" "}
          {group.creator_id === data.account && " · You’re the admin"} ·{" "}
          {open
            ? "Open until " + when(group.deadline)
            : group.status === "locked"
              ? "Checkout"
              : group.status}
        </p>
      </header>
      {open && (
        <Card className="panel">
          <div className="flex flex-wrap gap-4 items-center">
            <Badge className="gap-2 tabular-nums text-base px-3 py-2">
              <Clock3 size={18} />
              {remaining(group.deadline)} left
            </Badge>
            <div className="flex-1 min-w-48">
              <b>Checkout starts automatically if the minimum is met.</b>
              <p className="meta">
                Remove items freely before time runs out. Then pay within{" "}
                {data.payment_minutes} minutes or a {money(data.penalty)} fee
                applies next time.
              </p>
            </div>
            <div className="actions">
              <Button
                variant="outline"
                onClick={() =>
                  action.run(async () => {
                    await navigator.clipboard.writeText(location.href);
                    say("Invite link copied");
                  })
                }
              >
                Copy invite
              </Button>
              {!group.joined && open && (
                <Button
                  onClick={() =>
                    action.run(async () => {
                      await api(base + "/join", "POST");
                      await Promise.all([live.load(), reload()]);
                    })
                  }
                >
                  Join this gate order
                </Button>
              )}
            </div>
          </div>
        </Card>
      )}
      {group.status === "cancelled" && (
        <Card className="panel">
          <h2>{group.reason}</h2>
          <p>
            {group.payment === "failed"
              ? money(data.penalty) + " will be added to your next checkout."
              : group.payment === "refunded"
                ? "Your demo payment was refunded."
                : "No penalty for you."}
          </p>
        </Card>
      )}
      {!open && group.status === "open" && (
        <p>Checking the restaurant minimum…</p>
      )}
      {group.status === "locked" && group.pay_until && (
        <Card className="panel">
          <h2>Price Breakdown &amp; Checkout · {remaining(group.pay_until)} left</h2>
          {!group.payment ? (
            <p>No items to pay for.</p>
          ) : (
            payment.value && (
              <div className="stack">
                <div className="between">
                  <span>Food subtotal</span>
                  <b>{money(payment.value.food_subtotal)}</b>
                </div>
                <div className="between">
                  <span>Delivery share</span>
                  <b>{money(payment.value.delivery_charge)}</b>
                </div>
                <div className="between">
                  <span>Platform fee</span>
                  <b>{money(payment.value.platform_fee)}</b>
                </div>
                <div className="between">
                  <span>GST (5%)</span>
                  <b>{money(payment.value.gst)}</b>
                </div>
                {payment.value.fees.map((fee, i) => (
                  <div className="between" key={i}>
                    <span>Previous missed checkout fee</span>
                    <b>{money(fee.amount)}</b>
                  </div>
                ))}
                <div className="between">
                  <b>Total payable</b>
                  <b>{money(payment.value.total)}</b>
                </div>
                {payment.value.paid ? (
                  <div className="actions">
                    {payment.value.all_paid ? (
                      <Button
                        disabled={action.busy}
                        onClick={() =>
                          action.run(async () => {
                            await api(base + "/place-order", "POST");
                            await Promise.all([live.load(), reload(), delivery.load()]);
                          })
                        }
                      >
                        Place Order
                      </Button>
                    ) : (
                      <p>Payment cleared · Waiting for classmates to pay</p>
                    )}
                  </div>
                ) : (
                  <>
                    <div className="actions">
                      <Button
                        disabled={action.busy}
                        onClick={() =>
                          action.run(async () => {
                            await api(base + "/payment", "POST", {
                              accepted_total: payment.value!.total,
                              success: true,
                            });
                            await Promise.all([
                              payment.load(),
                              live.load(),
                              reload(),
                            ]);
                          })
                        }
                      >
                        Mock Pay {money(payment.value.total)}
                      </Button>
                      <Dialog>
                        <DialogTrigger asChild>
                          <Button variant="outline">Back out</Button>
                        </DialogTrigger>
                        <DialogContent>
                          <DialogTitle>Leave this order?</DialogTitle>
                          <DialogDescription>
                            This cancels the group order and refunds classmates
                            who paid. A {money(data.penalty)} fee will be added
                            to your next checkout.
                          </DialogDescription>
                          <DialogFooter>
                            <DialogClose asChild>
                              <Button variant="outline">Keep my order</Button>
                            </DialogClose>
                            <DialogClose asChild>
                              <Button
                                disabled={action.busy}
                                onClick={() =>
                                  action.run(async () => {
                                    await api(base + "/withdraw", "POST");
                                    await Promise.all([live.load(), reload()]);
                                  })
                                }
                              >
                                Confirm withdrawal
                              </Button>
                            </DialogClose>
                          </DialogFooter>
                        </DialogContent>
                      </Dialog>
                    </div>
                    <small>
                      Backing out now or missing payment adds{" "}
                      {money(data.penalty)} to your next checkout.
                    </small>
                  </>
                )}
              </div>
            )
          )}
        </Card>
      )}
      {(action.error ||
        bill.error ||
        cart.error ||
        charge.error ||
        (group.status === "locked" && payment.error) ||
        delivery.error) && (
          <p role="alert" className="error">
            {action.error ||
              bill.error ||
              cart.error ||
              charge.error ||
              (group.status === "locked" && payment.error) ||
              delivery.error}
          </p>
        )}
      <p role="status">{notice}</p>
      {group.joined && (
        <div className="split">
          <div className="stack">
            <h2>Group basket</h2>
            {cart.value?.map((i) => (
              <div className="line between" key={i.id}>
                <div>
                  <b>{data.items.find((m) => m.id === i.menu_item_id)?.name}</b>
                  <p className="meta">
                    {i.quantity} × ·{" "}
                    {i.student_id === data.account
                      ? "Your item"
                      : "Classmate’s item"}
                  </p>
                </div>
                {open && i.student_id === data.account && (
                  <div className="actions">
                    <Button
                      disabled={action.busy}
                      variant="outline"
                      onClick={() =>
                        action.run(async () => {
                          if (i.quantity <= 1) {
                            await api("/cart/items/" + i.id, "DELETE");
                          } else {
                            await api("/cart/items/" + i.id, "PATCH", {
                              quantity: i.quantity - 1,
                            });
                          }
                          await refresh();
                        })
                      }
                    >
                      −
                    </Button>
                    <Button
                      disabled={action.busy || i.quantity >= 20}
                      variant="outline"
                      onClick={() =>
                        action.run(async () => {
                          await api("/cart/items/" + i.id, "PATCH", {
                            quantity: i.quantity + 1,
                          });
                          await refresh();
                        })
                      }
                    >
                      +
                    </Button>
                    <Button
                      disabled={action.busy}
                      variant="outline"
                      onClick={() =>
                        action.run(async () => {
                          await api("/cart/items/" + i.id, "DELETE");
                          await refresh();
                        })
                      }
                    >
                      Remove
                    </Button>
                  </div>
                )}
              </div>
            ))}
            {open && (
              <>
                <h3>Add to this cart</h3>
                {data.items
                  .filter((i) => i.restaurant_id === group.restaurant_id)
                  .map((i) => (
                    <div className="line between" key={i.id}>
                      <span>
                        {i.name} · {money(i.price)}
                      </span>
                      <Button
                        disabled={action.busy}
                        variant="outline"
                        onClick={() =>
                          action.run(async () => {
                            await api("/cart/items", "POST", {
                              group_order_id: id,
                              menu_item_id: i.id,
                              quantity: 1,
                            });
                            await refresh();
                          })
                        }
                      >
                        Add
                      </Button>
                    </div>
                  ))}
              </>
            )}
          </div>
          <aside className="panel">
            {bill.value && (
              <>
                <h2>{money(bill.value.total_amount)}</h2>
                <Progress
                  value={Math.min(
                    100,
                    (bill.value.total_amount /
                      Math.max(1, bill.value.minimum_order)) *
                    100,
                  )}
                />
                <p>
                  {bill.value.meets_minimum_order
                    ? "Restaurant minimum reached"
                    : money(
                      bill.value.minimum_order - bill.value.total_amount,
                    ) + " to the restaurant minimum"}
                </p>
                {bill.value.contributions.map((c) => (
                  <div className="between" key={c.student_id}>
                    <span>
                      {c.student_id === data.account ? "You" : "Classmate"}
                    </span>
                    <b>{money(c.amount)}</b>
                  </div>
                ))}
                {open &&
                  group.creator_id === data.account &&
                  bill.value.meets_minimum_order && (
                    <Button
                      disabled={action.busy}
                      onClick={() =>
                        action.run(async () => {
                          await api(base + "/lock", "POST");
                          await Promise.all([
                            live.load(),
                            reload(),
                            payment.load(),
                          ]);
                        })
                      }
                    >
                      End Timer &amp; Lock Cart
                    </Button>
                  )}
              </>
            )}
            {delivery.value && (() => {
              const progressByStatus: Record<string, number> = {
                unassigned: 15,
                assigned: 25,
                accepted: 40,
                picked_up: 60,
                out_for_delivery: 80,
                arrived_at_gate: 95,
                completed: 100,
              };
              const pct = progressByStatus[delivery.value.status] ?? 20;
              const pinX = 24 + (252 * pct) / 100;
              return (
                <div className="stack">
                  <div className="between">
                    <b>Delivery · {delivery.value.status}</b>
                    <small>{delivery.value.delivery_gate}</small>
                  </div>
                  <svg
                    viewBox="0 0 300 84"
                    className="w-full rounded-xl border bg-slate-950/90 p-2"
                    aria-label="Live campus delivery map"
                  >
                    <line
                      x1="24"
                      y1="44"
                      x2="276"
                      y2="44"
                      stroke="#334155"
                      strokeWidth="4"
                      strokeDasharray="6 4"
                    />
                    <line
                      x1="24"
                      y1="44"
                      x2={pinX}
                      y2="44"
                      stroke="#f97316"
                      strokeWidth="4"
                    />
                    <circle cx="24" cy="44" r="6" fill="#38bdf8" />
                    <circle cx="276" cy="44" r="6" fill="#22c55e" />
                    <circle cx={pinX} cy="44" r="8" fill="#f97316" />
                    <text x="12" y="70" fill="#cbd5e1" fontSize="9">
                      {delivery.value.pickup_location.slice(0, 18)}
                    </text>
                    <text x="200" y="70" fill="#cbd5e1" fontSize="9">
                      {delivery.value.delivery_gate.slice(0, 18)}
                    </text>
                  </svg>
                  {liveLocation.value && (
                    <small>
                      Live GPS: {liveLocation.value.latitude.toFixed(4)},{" "}
                      {liveLocation.value.longitude.toFixed(4)}
                    </small>
                  )}
                  {myParcel && (
                    <small>
                      Your parcel: <b>{myParcel.collection_status}</b>
                      {myOtpNotification ? " · " + myOtpNotification.message : ""}
                    </small>
                  )}
                  {deliveryHistory.value && deliveryHistory.value.length > 0 && (
                    <small>
                      Latest update:{" "}
                      {deliveryHistory.value[deliveryHistory.value.length - 1].new_status}
                    </small>
                  )}
                  {group.status === "ordered" && (
                    <Button
                      disabled={action.busy}
                      onClick={() =>
                        action.run(async () => {
                          await api(base + "/complete-delivery", "POST");
                          await Promise.all([
                            live.load(),
                            reload(),
                            delivery.load(),
                            deliveryHistory.load(),
                            parcels.load(),
                          ]);
                        })
                      }
                    >
                      Complete Delivery (End Order)
                    </Button>
                  )}
                </div>
              );
            })()}
            {charge.value && (
              <div className="stack receipt">
                <div className="between">
                  <b>Order receipt</b>
                  <small>
                    Delivery {money(charge.value.total_delivery_fee)} ·{" "}
                    {charge.value.allocation_method} split
                  </small>
                </div>
                {charge.value.breakdown.map((c) => (
                  <div className="between line" key={c.student_id}>
                    <span>
                      {c.student_id === data.account ? "You" : "Classmate"}
                      <small>
                        {" "}
                        · Food {money(c.food_subtotal)} + Delivery{" "}
                        {money(c.delivery_fee_share)}
                      </small>
                    </span>
                    <b>{money(c.total_contribution)}</b>
                  </div>
                ))}
                {(group.payment === "paid" || payment.value?.paid) && (
                  <Badge className="gap-2 w-fit">Payment settled</Badge>
                )}
              </div>
            )}
            {ordered &&
              payment.value &&
              !payment.value.paid &&
              !charge.value && (
                <Button
                  disabled={action.busy}
                  onClick={() =>
                    action.run(async () => {
                      await api(base + "/payment", "POST", {
                        accepted_total: payment.value!.total,
                        success: true,
                      });
                      await payment.load();
                    })
                  }
                >
                  Mock pay {money(payment.value.total)}
                </Button>
              )}
          </aside>
        </div>
      )}
    </section>
  );
}
