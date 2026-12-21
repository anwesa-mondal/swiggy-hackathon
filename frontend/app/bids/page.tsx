"use client";
import { useSearchParams } from "next/navigation";
import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import {
  useCampus,
  useResource,
  useAction,
  money,
  when,
  type Bid,
  type Pool,
  type Commitment,
} from "@/lib/campus";
interface Terms {
  penalty: number;
  payment_minutes: number;
  maximum_unit_price: number;
  free_until: string;
}
export default function Bids() {
  const { data, api, token } = useCampus();
  const pools = useResource<Pool[]>("/campus-bids/pools", 5000);
  const id = useSearchParams().get("id") || "";
  const [create, show] = useState(false);
  const [bid, select] = useState<Bid | null>(null);
  const [accept, agree] = useState(false);
  const action = useAction();
  const [note, say] = useState("");
  const offers = useResource<Bid[]>(
    id ? "/campus-bids/pools/" + id + "/offers" : null,
    2500,
  );
  const me = useResource<{
    commitments: Commitment[];
    penalties: { amount: number; settled: string | null }[];
  }>("/campus-bids/me", 5000);
  const terms = useResource<Terms>(
    bid ? "/campus-bids/offers/" + bid.id + "/invite" : null,
  );
  useEffect(() => {
    const socket = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        "/gateway/campus-bids/live",
    );
    socket.onopen = () => socket.send(token);
    socket.onmessage = (event) => {
      if (JSON.parse(event.data).events?.length) {
        void offers.load();
        void pools.load();
        void me.load();
      }
    };
    return () => {
      socket.onopen = null;
      socket.onmessage = null;
      socket.close();
    };
  }, [token, offers.load, pools.load, me.load]);
  if (!data) return null;
  const fees =
    me.value?.penalties.reduce(
      (sum, p) => sum + (p.settled ? 0 : Number(p.amount)),
      0,
    ) ?? 0;
  function choose(id: string) {
    history.replaceState(null, "", id ? "?id=" + id : "/bids");
  }
  async function refresh() {
    await Promise.all([offers.load(), me.load(), pools.load()]);
  }
  return (
    <section className="page">
      <header>
        <p className="meta">{data.college}</p>
        <div className="between">
          <h1 className="sr-only">Campus Bids</h1>
          <Button onClick={() => show(true)}>Create food request</Button>
        </div>
      </header>
      {(action.error || offers.error || pools.error || me.error) && (
        <p role="alert" className="error">
          {action.error || offers.error || pools.error || me.error}
        </p>
      )}
      {note && <p role="status">{note}</p>}
      {me.value?.commitments.some((l) =>
        ["locked", "payable", "waiting"].includes(l.status),
      ) && (
        <section className="stack">
          <h2>Your commitments</h2>
          {me.value.commitments
            .filter((l) => ["locked", "payable", "waiting"].includes(l.status))
            .map((l) => (
              <div className="panel" key={l.id}>
                <div className="between">
                  <strong>
                    {l.quantity} meal · {l.status}
                  </strong>
                  <Button variant="outline" onClick={() => choose(l.pool)}>
                    See offer
                  </Button>
                </div>
                {l.status === "payable" && (
                  <Button onClick={() => choose(l.pool)}>
                    Review final payment
                  </Button>
                )}
              </div>
            ))}
        </section>
      )}
      {id ? (
        <>
          <div className="between">
            <h2>Compare offers</h2>
            <Button variant="ghost" onClick={() => choose("")}>
              All demand pools
            </Button>
          </div>
          <div className="cards">
            {offers.value?.map((b) => {
              const lock = me.value?.commitments.find(
                (l) =>
                  l.bid === b.id &&
                  ["locked", "waiting", "payable", "paid"].includes(l.status),
              );
              return (
                <Card key={b.id} className="panel">
                  <small>{b.restaurant_name}</small>
                  <h3>{b.meal.name}</h3>
                  <p>{b.meal.portions.join(" + ")}</p>
                  <b className="price">
                    {money(b.price ?? b.estimate.price ?? b.tiers[0].price)}{" "}
                    <small>per meal</small>
                  </b>
                  <span>
                    {b.locked_meals} meals committed · {b.status}
                  </span>
                  {b.estimate.next && (
                    <>
                      <Progress
                        value={
                          (100 * b.locked_meals) /
                          (b.locked_meals + b.estimate.remaining)
                        }
                      />
                      <span>
                        {b.estimate.remaining} more to unlock{" "}
                        {money(b.estimate.next.price)}
                      </span>
                    </>
                  )}
                  <small>
                    Delivery {when(b.meal.delivery)} · Lowest{" "}
                    {money(b.tiers.at(-1)!.price)}
                  </small>
                  {b.status === "open" && !lock && (
                    <Button
                      onClick={() => {
                        select(b);
                        agree(false);
                      }}
                    >
                      Lock my meal
                    </Button>
                  )}
                  {lock?.status === "payable" && fees > 0 && (
                    <p>Previous cancellation fees · {money(fees)}</p>
                  )}
                  {lock?.status === "payable" && (
                    <Button
                      disabled={action.busy}
                      onClick={() =>
                        action.run(async () => {
                          await api(
                            "/campus-bids/offers/" +
                              b.id +
                              "/pay?accepted_fees=" +
                              fees.toFixed(2),
                            "POST",
                          );
                          await refresh();
                          say("Mock payment confirmed");
                        })
                      }
                    >
                      Mock pay {money(b.price * lock.quantity + fees)}
                    </Button>
                  )}
                  {lock &&
                    ["locked", "waiting", "payable"].includes(lock.status) && (
                      <Button
                        variant="outline"
                        onClick={() =>
                          action.run(async () => {
                            if (
                              confirm(
                                lock.status === "payable"
                                  ? "Cancel after the deadline and accept the disclosed cancellation fee?"
                                  : "Cancel your commitment?",
                              )
                            ) {
                              await api(
                                "/campus-bids/offers/" + b.id + "/cancel",
                                "POST",
                              );
                              await refresh();
                            }
                          })
                        }
                      >
                        Cancel commitment
                      </Button>
                    )}
                  <Button
                    variant="ghost"
                    onClick={() =>
                      action.run(async () => {
                        await navigator.clipboard.writeText(location.href);
                        say("Campus invite copied");
                      })
                    }
                  >
                    Copy invite
                  </Button>
                </Card>
              );
            })}
          </div>
          {offers.value?.length === 0 && <p>Waiting for a restaurant offer.</p>}
        </>
      ) : (
        <section className="stack">
          <h2>Campus demand</h2>
          {pools.value?.map((p) => (
            <Card key={p.id} className="panel">
              <div className="between">
                <h3 className="capitalize">{p.cuisine}</h3>
                <span className="chip">{p.live_offers} live offers</span>
              </div>
              <p>
                {p.students} interested · Under {money(p.budget)} ·{" "}
                {data.gates.find((g) => g.id === p.gate)?.gate_name} ·{" "}
                {when(p.starts)}
              </p>
              <Button variant="outline" onClick={() => choose(p.id)}>
                Compare meals
              </Button>
            </Card>
          ))}
          {pools.value?.length === 0 && (
            <p>Create your campus’s first food request.</p>
          )}
        </section>
      )}
      <Dialog
        open={!!bid}
        onOpenChange={(v) => {
          if (!v) select(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Lock {bid?.meal.name}</DialogTitle>
            <DialogDescription>
              No upfront payment. Your final price is frozen when the deal
              closes.
            </DialogDescription>
          </DialogHeader>
          {terms.value && bid && (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                void action.run(async () => {
                  const l = await api<Commitment>(
                    "/campus-bids/offers/" + bid.id + "/lock",
                    "POST",
                    {
                      quantity: Number(f.get("qty")),
                      maximum: terms.value!.maximum_unit_price,
                      accept_terms: accept,
                    },
                  );
                  select(null);
                  say("Meal " + l.status);
                  await refresh();
                });
              }}
            >
              <p>
                Maximum {money(terms.value.maximum_unit_price)} per meal. Free
                cancellation until {when(terms.value.free_until)}. Pay within{" "}
                {terms.value.payment_minutes} minutes. Eligible late
                cancellations incur {money(terms.value.penalty)}.
              </p>
              <label>
                Meals
                <Input
                  name="qty"
                  type="number"
                  min="1"
                  defaultValue="1"
                  required
                />
              </label>
              <label className="row">
                <Checkbox
                  checked={accept}
                  onCheckedChange={(x) => agree(x === true)}
                />
                I accept the price and cancellation terms
              </label>
              <Button disabled={!accept || action.busy}>
                Confirm commitment
              </Button>
            </form>
          )}
          {terms.error && <p role="alert">{terms.error}</p>}
        </DialogContent>
      </Dialog>
      <Dialog open={create} onOpenChange={show}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New food request</DialogTitle>
            <DialogDescription>
              Find classmates with a compatible budget and delivery window.
            </DialogDescription>
          </DialogHeader>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void action.run(async () => {
                const p = await api<Pool>("/campus-bids/pools", "POST", {
                  cuisine: f.get("cuisine"),
                  dishes: String(f.get("dishes"))
                    .split(",")
                    .map((x) => x.trim()),
                  diet: f.get("diet"),
                  budget: Number(f.get("budget")),
                  quantity: Number(f.get("quantity")),
                  gate: f.get("gate"),
                  starts: new Date(String(f.get("start"))).toISOString(),
                  ends: new Date(String(f.get("end"))).toISOString(),
                });
                show(false);
                choose(p.id);
                await pools.load();
              });
            }}
          >
            {[
              "cuisine",
              "dishes",
              "diet",
              "budget",
              "quantity",
              "start",
              "end",
            ].map((n) => (
              <label key={n} className="capitalize">
                {n}
                <Input
                  name={n}
                  type={
                    ["start", "end"].includes(n)
                      ? "datetime-local"
                      : ["quantity", "budget"].includes(n)
                        ? "number"
                        : "text"
                  }
                  min="1"
                  required
                />
              </label>
            ))}
            <label>
              Gate
              <NativeSelect name="gate" defaultValue={data.gate || ""}>
                {data.gates.map((g) => (
                  <NativeSelectOption key={g.id} value={g.id}>
                    {g.gate_name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </label>
            <Button disabled={action.busy}>Find campus deal</Button>
            {action.error && <p>{action.error}</p>}
          </form>
        </DialogContent>
      </Dialog>
    </section>
  );
}
