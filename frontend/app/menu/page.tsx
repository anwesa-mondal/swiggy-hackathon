"use client";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCampus, useAction, money } from "@/lib/campus";
export default function Menu() {
  const { data, api, reload, gatePicker } = useCampus();
  const id = useSearchParams().get("id") || "";
  const router = useRouter();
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
      <div className="between">
        <h2>Menu</h2>
        <Button
          disabled={action.busy}
          onClick={() =>
            action.run(async () => {
              if (!data.gate) {
                gatePicker();
                return;
              }
              const g = await api<{ id: string }>("/campus/groups", "POST", {
                restaurant: r.id,
                gate: data.gate,
              });
              await reload();
              router.push("/groups?id=" + g.id);
            })
          }
        >
          Start shared cart
        </Button>
      </div>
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
            <p>
              {i.diet} · Serves {i.servings} · ★ {i.rating}
            </p>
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
