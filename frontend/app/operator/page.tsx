"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useCampus,
  useAction,
  useResource,
  when,
  money,
  type Pool,
  type Bid,
} from "@/lib/campus";
export default function Operator() {
  const { operators, api } = useCampus();
  const [view, set] = useState("Demand");
  const [pool, choose] = useState<Pool | null>(null);
  const [count, tiers] = useState(1);
  const demand = useResource<Pool[]>(
    operators.length ? "/campus-bids/restaurant/demand" : null,
    5000,
  );
  const offers = useResource<(Bid & { college: string; name: string })[]>(
    operators.length ? "/campus/operator/offers" : null,
    5000,
  );
  const orders = useResource<
    {
      id: string;
      restaurant: string;
      status: string;
      bill: { quantity?: number; total: number };
    }[]
  >(operators.length ? "/campus-bids/restaurant/orders" : null, 5000);
  const act = useAction();
  if (!operators.length)
    return (
      <p>Sign in with a mapped restaurant account to open this workspace.</p>
    );
  return (
    <section className="page">
      <h1 className="sr-only">Restaurant workspace</h1>
      <Tabs value={view} onValueChange={set}>
        <TabsList>
          {["Demand", "My offers", "Orders"].map((t) => (
            <TabsTrigger key={t} value={t}>
              {t}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {(act.error || demand.error || offers.error || orders.error) && (
        <p role="alert" className="error">
          {act.error || demand.error || offers.error || orders.error}
        </p>
      )}
      {view === "Demand" &&
        demand.value?.map((p) => (
          <Card key={p.id} className="panel">
            <div className="between">
              <h3 className="capitalize">{p.cuisine}</h3>
              <span>{p.college}</span>
            </div>
            <p>
              {p.students} students · {p.meals} meals · {money(p.budget)} max ·
              Delivery {when(p.starts)}
            </p>
            <Button
              variant="outline"
              onClick={() => {
                choose(p);
                tiers(1);
              }}
            >
              Submit offer
            </Button>
          </Card>
        ))}
      {view === "My offers" &&
        offers.value?.map((b) => (
          <Card key={b.id} className="panel">
            <b>
              {b.name} · {b.college}
            </b>
            <h3>{b.meal.name}</h3>
            <span>
              {b.status} · Closes {when(b.deadline)}
            </span>
            <p>
              {b.tiers
                .map((t) => t.minimum + " meals at " + money(t.price))
                .join(" / ")}
            </p>
            <div className="actions">
              {(b.status === "restaurant_review"
                ? ["honour", "cancel"]
                : ["open", "payment", "replacement"].includes(b.status)
                  ? ["cancel"]
                  : []
              ).map((decision) => (
                <Button
                  key={decision}
                  variant="outline"
                  onClick={() =>
                    act.run(async () => {
                      if (confirm(decision + " this offer?")) {
                        await api(
                          "/campus-bids/restaurant/offers/" +
                            b.id +
                            "/" +
                            decision,
                          "POST",
                        );
                        await offers.load();
                      }
                    })
                  }
                >
                  {decision}
                </Button>
              ))}
            </div>
          </Card>
        ))}
      {view === "Orders" && (
        <>
          {orders.value?.map((o) => (
            <Card className="panel" key={o.id}>
              <h3>{operators.find((r) => r.id === o.restaurant)?.name}</h3>
              <p>
                {money(o.bill.total)} · {o.status}
              </p>
              <div className="actions">
                {["preparing", "arriving", "delivered"].map((s) => (
                  <Button
                    key={s}
                    variant="outline"
                    onClick={() =>
                      act.run(async () => {
                        await api(
                          "/campus-bids/restaurant/orders/" +
                            o.id +
                            "/tracking?status=" +
                            s,
                          "POST",
                        );
                        await orders.load();
                      })
                    }
                  >
                    {s}
                  </Button>
                ))}
              </div>
            </Card>
          ))}
          {!orders.value?.length && (
            <p>Confirmed bulk and party orders will appear here.</p>
          )}
        </>
      )}
      <Dialog
        open={!!pool}
        onOpenChange={(v) => {
          if (!v) choose(null);
        }}
      >
        <DialogContent className="max-h-[88vh] overflow-auto">
          <DialogHeader>
            <DialogTitle>Offer a campus meal</DialogTitle>
            <DialogDescription>
              Prices include all fees. The first tier sets the minimum order
              count.
            </DialogDescription>
          </DialogHeader>
          {pool && (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                void act.run(async () => {
                  await api(
                    "/campus-bids/pools/" + pool.id + "/offers",
                    "POST",
                    {
                      restaurant: f.get("restaurant"),
                      capacity: Number(f.get("capacity")),
                      deadline: new Date(
                        String(f.get("deadline")),
                      ).toISOString(),
                      tiers: Array.from({ length: count }, (_, i) => ({
                        minimum: Number(f.get("min" + i)),
                        price: Number(f.get("price" + i)),
                      })),
                      meal: {
                        name: f.get("name"),
                        description: f.get("description"),
                        portions: String(f.get("portions")).split(","),
                        dietary_information: f.get("diet"),
                        original_price: Number(f.get("original")),
                        preparation_minutes: Number(f.get("prep")),
                        images: String(f.get("image") || "").trim()
                          ? [f.get("image")]
                          : [],
                        included_charges: {},
                        delivery: pool.starts,
                      },
                    },
                  );
                  choose(null);
                  set("My offers");
                  await offers.load();
                });
              }}
            >
              <label>
                Restaurant
                <NativeSelect name="restaurant">
                  {operators.map((r) => (
                    <NativeSelectOption value={r.id} key={r.id}>
                      {r.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </label>
              <label>
                Meal name
                <Input name="name" required />
              </label>
              <label>
                Description
                <Textarea name="description" required />
              </label>
              <label>
                Included dishes and portions
                <Input name="portions" required />
              </label>
              <label>
                Diet
                <Input name="diet" defaultValue={pool.diet} required />
              </label>
              <label>
                Photo URL (optional)
                <Input type="url" name="image" />
              </label>
              {["original", "capacity", "prep"].map((v, i) => (
                <label key={v}>
                  {
                    [
                      "Original price",
                      "Capacity in meals",
                      "Preparation minutes",
                    ][i]
                  }
                  <Input type="number" name={v} min="1" required />
                </label>
              ))}
              <label>
                Commitment deadline
                <Input type="datetime-local" name="deadline" required />
              </label>
              {Array.from({ length: count }, (_, i) => (
                <div className="row" key={i}>
                  <label>
                    Minimum meals
                    <Input type="number" min="1" name={"min" + i} required />
                  </label>
                  <label>
                    Inclusive price
                    <Input
                      type="number"
                      min="1"
                      step="0.01"
                      name={"price" + i}
                      required
                    />
                  </label>
                </div>
              ))}
              <Button
                type="button"
                variant="outline"
                onClick={() => tiers(count + 1)}
              >
                Add tier
              </Button>
              {act.error && <p role="alert">{act.error}</p>}
              <Button disabled={act.busy}>Publish offer</Button>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </section>
  );
}
