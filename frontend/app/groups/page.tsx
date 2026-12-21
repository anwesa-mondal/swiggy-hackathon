"use client";
import { useSearchParams } from "next/navigation";
import { useState, useEffect } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
  const group = data?.groups.find((g) => g.id === id);
  const base = "/groups/" + id;
  const bill = useResource<Summary>(
    group?.joined && group.status === "open" ? base + "/summary" : null,
    5000,
  );
  const cart = useResource<
    { id: string; menu_item_id: string; quantity: number; student_id: string }[]
  >(group?.joined ? "/cart/" + id : null, 5000);
  const charge = useResource<{
    breakdown: { student_id: string; total_contribution: number }[];
  }>(group?.joined && group.status !== "open" ? base + "/charges" : null);
  const payment = useResource<{ paid: boolean; total: number }>(
    group?.joined && group.status === "ordered" ? base + "/payment" : null,
  );
  const delivery = useResource<{ status: string; delivery_gate: string }>(
    group?.joined && group.status !== "open" ? base + "/delivery" : null,
    10000,
  );
  async function refresh() {
    await Promise.all([reload(), bill.load(), cart.load()]);
  }
  if (!data) return null;
  if (!group)
    return (
      <section className="page">
        <h1 className="sr-only">Shared carts</h1>
        {id && <p>This cart is unavailable at your campus.</p>}
        {data.groups.map((g) => (
          <Card className="panel" key={g.id}>
            <h3>{g.name}</h3>
            <p>
              {g.delivery_gate} · {g.status} · {when(g.deadline)}
            </p>
            <Button
              variant="outline"
              onClick={() => {
                history.replaceState(null, "", "?id=" + g.id);
              }}
            >
              View cart
            </Button>
          </Card>
        ))}
        {!data.groups.length && (
          <Link href="/">Find a restaurant to start a cart</Link>
        )}
      </section>
    );
  const open = group.status === "open" && Date.parse(group.deadline) > now;
  return (
    <section className="page">
      <header>
        <Link href="/groups">← Shared carts</Link>
        <h1>{group.name}</h1>
        <p>
          {group.delivery_gate} ·{" "}
          {open ? "Open until " + when(group.deadline) : group.status}
        </p>
      </header>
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
                await reload();
              })
            }
          >
            Join this gate order
          </Button>
        )}
      </div>
      {(action.error ||
        bill.error ||
        cart.error ||
        charge.error ||
        payment.error ||
        delivery.error) && (
        <p role="alert" className="error">
          {action.error ||
            bill.error ||
            cart.error ||
            charge.error ||
            payment.error ||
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
                  <Button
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
                {group.creator_id === data.account && open && (
                  <Button
                    disabled={action.busy || !bill.value.meets_minimum_order}
                    onClick={() =>
                      action.run(async () => {
                        await api(base + "/checkout", "POST");
                        await reload();
                        say("Shared order confirmed");
                      })
                    }
                  >
                    Confirm group order
                  </Button>
                )}
              </>
            )}
            {delivery.value && (
              <p>
                Delivery · {delivery.value.status} ·{" "}
                {delivery.value.delivery_gate}
              </p>
            )}
            {charge.value?.breakdown.map((c) => (
              <p key={c.student_id}>
                {c.student_id === data.account ? "You" : "Classmate"} ·{" "}
                {money(c.total_contribution)}
              </p>
            ))}
            {payment.value &&
              (payment.value.paid ? (
                <b>Contribution paid</b>
              ) : (
                <Button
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
              ))}
          </aside>
        </div>
      )}
    </section>
  );
}
