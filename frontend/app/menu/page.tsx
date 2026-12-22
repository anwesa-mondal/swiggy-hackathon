"use client";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCampus, useAction, money } from "@/lib/campus";
export default function Menu() {
  const { data, api, reload, gatePicker } = useCampus();
  const id = useSearchParams().get("id") || "";
  const router = useRouter();
  const [minutes, setMinutes] = useState("15");
  const action = useAction();
  const r = data?.restaurants.find((r) => r.id === id);
  if (!data || !r) return <p>Select a restaurant from Discover.</p>;
  return (
    <section className="page">
      <header>
        <Link href="/">← Discover</Link>
        <h1>{r.name}</h1>
        <p>
          {r.eta} min · Minimum {money(r.minimum_order)} · {data.college}
        </p>
      </header>
      {r.image && (
        <aside>
          <img
            className="rounded-xl max-h-64 object-cover w-full"
            src={r.image}
            alt={r.alt}
          />
          <a className="credit" href={r.source}>
            {r.alt} · {r.credit} · {r.license}
          </a>
        </aside>
      )}
      <Card className="panel">
        <div className="between flex-wrap gap-4">
          <div>
            <h2>Order with classmates</h2>
            <p>
              {data.gates.find((g) => g.id === data.gate)?.gate_name || "Choose a gate"} · Pick a dish below to start a shared cart at {data.college}
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-sm font-medium">
              Cart timer (minutes)
              <Input
                type="number"
                min={1}
                max={1440}
                value={minutes}
                className="mt-1 w-32"
                onChange={(e) => setMinutes(e.target.value)}
              />
            </label>
          </div>
        </div>
        <small>
          At the minimum, checkout opens when time runs out. Pay within{" "}
          {data.payment_minutes} minutes. Backing out then or missing payment
          adds {money(data.penalty)} to your next checkout.
        </small>
      </Card>
      <h2>Menu</h2>
      {action.error && <p role="alert">{action.error}</p>}
      {data.items
        .filter((i) => i.restaurant_id === id)
        .map((i) => (
          <Card key={i.id} className="panel">
            <div className="between">
              <div className="row">
                {i.image && (
                  <img
                    className="dish-thumb"
                    src={i.image}
                    alt={
                      data.photos?.find((p) => p.item === i.id)?.alt || i.name
                    }
                    onError={(e) => {
                      e.currentTarget.hidden = true;
                    }}
                  />
                )}
                <h3>{i.name}</h3>
              </div>
              <b>{money(i.price)}</b>
            </div>
            <div className="between flex-wrap gap-2">
              <p>
                {i.diet} · Serves {i.servings} · ★ {i.rating}
              </p>
              <Button
                disabled={
                  action.busy ||
                  !Number.isInteger(+minutes) ||
                  +minutes < 1 ||
                  +minutes > 1440
                }
                onClick={() =>
                  action.run(async () => {
                    if (!data.gate) {
                      gatePicker();
                      return;
                    }
                    const g = await api<{ id: string }>(
                      "/campus/groups",
                      "POST",
                      {
                        restaurant: r.id,
                        gate: data.gate,
                        minutes: +minutes,
                      },
                    );
                    await api("/cart/items", "POST", {
                      group_order_id: g.id,
                      menu_item_id: i.id,
                      quantity: 1,
                    });
                    await reload();
                    router.push("/groups?id=" + g.id);
                  })
                }
              >
                Add &amp; Start Shared Cart
              </Button>
            </div>
            <small>
              {i.allergens.length
                ? "Contains " + i.allergens.join(", ")
                : "No listed allergens"}
            </small>
            {data.photos
              ?.filter((p) => p.item === i.id)
              .map((p) => (
                <a className="credit" key={p.item} href={p.source}>
                  {p.alt} · {p.credit} · {p.license}
                </a>
              ))}
          </Card>
        ))}
    </section>
  );
}
