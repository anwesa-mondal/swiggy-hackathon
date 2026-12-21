"use client";
import { Input } from "@/components/ui/input";
import { useSearchParams } from "next/navigation";
import { useState, useMemo, useRef, useEffect } from "react";
import Link from "next/link";
import { EventType } from "@tanstack/ai/client";
import { stream, useChat } from "@tanstack/ai-react";
import { Button } from "@/components/ui/button";
import {
  PromptInput,
  PromptInputBody,
  PromptInputTextarea,
  PromptInputFooter,
  PromptInputSubmit,
} from "@/components/ai-elements/prompt-input";
import {
  MessageScrollerProvider,
  MessageScroller,
  MessageScrollerViewport,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerButton,
} from "@/components/ui/message-scroller";
import { ArrowUp, Minus, Plus, Utensils } from "lucide-react";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card } from "@/components/ui/card";
import { Message, MessageContent } from "@/components/ui/message";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  useCampus,
  useAction,
  money,
  type Plan,
  type Bill,
} from "@/lib/campus";
export default function Chat() {
  const { api, data, reload, gatePicker } = useCampus();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [mode, setMode] = useState("balanced");
  const [sending, setSending] = useState("");
  const [notice, setNotice] = useState("");
  const [minutes, setMinutes] = useState("15");
  const [groups, setGroups] = useState<string[]>([]);
  const [swaps, setSwaps] = useState<
    {
      id: string;
      name: string;
      difference: number;
      updated_total: number;
      over_budget: boolean;
    }[]
  >([]);
  const [category, setCategory] = useState("");
  const [bill, setBill] = useState<Bill | null>(null);
  const sid = useSearchParams().get("id") || "";
  const current = useRef("");
  const pending = useRef("");
  const act = useAction();
  const root = "/chat-to-cart/sessions";
  useEffect(() => {
    const id = sid;
    if (id) {
      current.current = id;
      void api<Plan>(root + "/" + id)
        .then(setPlan)
        .catch((e) => setNotice(e.message));
    }
  }, [api, sid]);
  const connection = useMemo(
    () =>
      // The adapter invokes this transport only when a user submits a message.
      // eslint-disable-next-line react-hooks/refs
      stream(async function* (_messages, _data, _signal, input) {
        const id = current.current;
        const reply = await api<Plan>(root + "/" + id + "/messages", "POST", {
          text: pending.current,
        });
        setPlan(await api<Plan>(root + "/" + id));
        const result =
          reply.question ||
          reply.suggestion ||
          "Your updated meal plans are ready.";
        const messageId = crypto.randomUUID();
        yield {
          type: EventType.RUN_STARTED,
          threadId: input.threadId,
          runId: input.runId,
        };
        yield {
          type: EventType.TEXT_MESSAGE_START,
          messageId,
          role: "assistant",
        };
        yield {
          type: EventType.TEXT_MESSAGE_CONTENT,
          messageId,
          delta: result,
        };
        yield { type: EventType.TEXT_MESSAGE_END, messageId };
        yield {
          type: EventType.RUN_FINISHED,
          threadId: input.threadId,
          runId: input.runId,
        };
      }),
    [api],
  );
  const chat = useChat({ connection, threadId: sid || "new-cart" });
  const base = root + "/" + sid;
  async function start(req: Record<string, unknown>) {
    const p = await api<Plan>(root, "POST", req);
    setPlan(await api<Plan>(root + "/" + p.id));
    current.current = p.id;
    history.replaceState(null, "", "?id=" + p.id);
    setGroups([]);
    return p.id;
  }
  async function choose(cat: string, item: string | null, quantity?: number) {
    await api(base + "/selection", "POST", {
      category: cat,
      item,
      quantity,
      allow_smaller: quantity !== undefined,
    });
    setPlan(await api<Plan>(base));
    setSwaps([]);
    setCategory("");
  }
  const selected = plan?.carts?.[mode];
  if (!data) return null;
  const submit = async (message: string) => {
    if (!message.trim() || act.busy) return;
    await act.run(async () => {
      setSending(message.trim());
      try {
        if (!current.current) await start({ gate: data.gate });
        pending.current = message.trim();
        await chat.sendMessage(pending.current);
      } finally {
        setSending("");
      }
    });
  };
  return (
    <section className="chat-room">
      <h1 className="sr-only">Chat to Cart</h1>
      <MessageScrollerProvider>
        <MessageScroller>
          <MessageScrollerViewport>
            <MessageScrollerContent className="chat-transcript">
              {!sid && !sending && (
                <MessageScrollerItem className="chat-welcome">
                  <Utensils size={32} />
                  <h2>What’s everyone eating?</h2>
                  <p>
                    Tell me what you’re craving, how many people are eating and
                    your budget.
                  </p>
                  {data.prompts.map((p) => (
                    <Button
                      className="chat-suggestion"
                      variant="outline"
                      key={p.prompt}
                      onClick={() => submit(p.prompt)}
                    >
                      {p.prompt}
                    </Button>
                  ))}
                </MessageScrollerItem>
              )}
              {plan?.messages?.map((turn, i) => (
                <MessageScrollerItem key={i}>
                  <Message align="end">
                    <MessageContent>
                      <Bubble>
                        <BubbleContent>{turn.user}</BubbleContent>
                      </Bubble>
                    </MessageContent>
                  </Message>
                  <Message className="assistant-turn">
                    <MessageContent>
                      <Bubble>
                        <BubbleContent>
                          {Array.isArray(turn.reply)
                            ? "Your meal options are ready."
                            : turn.reply}
                        </BubbleContent>
                      </Bubble>
                    </MessageContent>
                  </Message>
                </MessageScrollerItem>
              ))}
              {sending && !plan?.messages?.some((m) => m.user === sending) && (
                <MessageScrollerItem>
                  <Message align="end">
                    <MessageContent>
                      <Bubble>
                        <BubbleContent>{sending}</BubbleContent>
                      </Bubble>
                    </MessageContent>
                  </Message>
                  <p role="status">Checking campus menus…</p>
                </MessageScrollerItem>
              )}
              {(act.error || chat.error || notice) && (
                <p className="error" role="alert">
                  {act.error || chat.error?.message || notice}
                </p>
              )}
              {plan?.minimum_feasible && !selected ? (
                <p>Minimum available total {money(plan.minimum_feasible)}</p>
              ) : null}
              {selected && (
                <details className="chat-options">
                  <summary>Browse dishes and lock items</summary>
                  {Object.entries(plan?.sections || {}).map(([cat, opts]) => (
                    <Card className="panel" key={cat}>
                      <div className="between">
                        <h3 className="capitalize">{cat}</h3>
                        {plan?.selection?.[cat] !== undefined && (
                          <Button
                            variant="ghost"
                            onClick={() => act.run(() => choose(cat, null))}
                          >
                            Unlock
                          </Button>
                        )}
                      </div>
                      {opts.map((i) => (
                        <div key={i.id} className="line between">
                          <div>
                            <div className="row">
                              {data.items.find((d) => d.id === i.id)?.image && (
                                <img
                                  className="dish-thumb"
                                  alt={
                                    data.photos?.find((p) => p.item === i.id)
                                      ?.alt || i.name
                                  }
                                  src={
                                    data.items.find((d) => d.id === i.id)?.image
                                  }
                                  onError={(e) => {
                                    e.currentTarget.hidden = true;
                                  }}
                                />
                              )}
                              <b>{i.name}</b>
                            </div>
                            <p className="meta">
                              {i.restaurant} · {i.quantity} × {money(i.price)}
                            </p>
                          </div>
                          <Button
                            variant="outline"
                            disabled={act.busy}
                            onClick={() => act.run(() => choose(cat, i.id))}
                          >
                            Lock item
                          </Button>
                        </div>
                      ))}
                    </Card>
                  ))}
                </details>
              )}
              {selected && plan && (
                <Card className="chat-cart">
                  <header>
                    <p className="meta">Suggested cart</p>
                    <h2>Food for {plan.requirements.people} people</h2>
                  </header>
                  <Tabs value={mode} onValueChange={setMode}>
                    <TabsList>
                      {Object.keys(plan.carts).map((k) => (
                        <TabsTrigger key={k} value={k} className="capitalize">
                          {k}
                        </TabsTrigger>
                      ))}
                    </TabsList>
                  </Tabs>
                  <div className="between">
                    <h2>{money(selected.total)}</h2>
                    <span className="chip">
                      {money(selected.remaining)} left
                    </span>
                  </div>
                  <p className="meta">
                    Budget {money(plan.budget)} · {money(selected.per_person)}{" "}
                    per guest · {selected.eta} min
                  </p>
                  {plan.requirements.categories
                    ?.filter((c) => c.budget)
                    .map((c) => (
                      <p className="meta" key={c.name}>
                        {c.name} ·{" "}
                        {money(
                          selected.groups
                            .flatMap((g) => g.items)
                            .filter((i) => i.category === c.name)
                            .reduce((sum, i) => sum + i.quantity * i.price, 0),
                        )}{" "}
                        of {money(c.budget!)}
                      </p>
                    ))}
                  {selected.groups.map((g) => (
                    <div className="stack line" key={g.restaurant}>
                      <h3>{g.name}</h3>
                      {g.items.map((i) => (
                        <div key={i.category} className="between">
                          <div>
                            <strong>{i.name}</strong>
                            <p className="meta">
                              {money(i.price)} each · {i.servings} servings each
                            </p>
                            <small>
                              {i.quantity * i.servings} servings for{" "}
                              {plan.requirements.people} people ·{" "}
                              {money(i.price * i.quantity)}
                            </small>
                          </div>
                          <div className="quantity">
                            <Button
                              aria-label={"Decrease " + i.name}
                              variant="ghost"
                              size="icon-sm"
                              disabled={act.busy || i.quantity <= 1}
                              onClick={() =>
                                act.run(() =>
                                  choose(i.category, i.id, i.quantity - 1),
                                )
                              }
                            >
                              <Minus />
                            </Button>
                            <b aria-live="polite">{i.quantity}</b>
                            <Button
                              aria-label={"Increase " + i.name}
                              variant="ghost"
                              size="icon-sm"
                              disabled={act.busy}
                              onClick={() =>
                                act.run(() =>
                                  choose(i.category, i.id, i.quantity + 1),
                                )
                              }
                            >
                              <Plus />
                            </Button>
                          </div>
                          <Button
                            disabled={act.busy}
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              act.run(async () => {
                                setSwaps(
                                  await api(
                                    base +
                                      "/swaps?category=" +
                                      encodeURIComponent(i.category) +
                                      "&mode=" +
                                      mode,
                                  ),
                                );
                                setCategory(i.category);
                              })
                            }
                          >
                            Swap
                          </Button>
                        </div>
                      ))}
                      <small>
                        Delivery {money(g.delivery)} · Packaging{" "}
                        {money(g.packaging)} · Tax {money(g.tax)} · Discount{" "}
                        {money(g.discount)}
                      </small>
                    </div>
                  ))}
                  <p>
                    Pickup ·{" "}
                    {data.gates.find(
                      (g) => g.id === (plan.requirements?.gate || data.gate),
                    )?.gate_name || "Choose gate"}
                  </p>
                  <Button
                    disabled={act.busy}
                    onClick={() =>
                      act.run(async () => {
                        setBill(await api<Bill>(base + "/review?mode=" + mode));
                      })
                    }
                  >
                    Review mock checkout
                  </Button>
                  <label className="text-sm">
                    Shared cart timer (minutes)
                    <Input
                      type="number"
                      min={1}
                      max={1440}
                      value={minutes}
                      disabled={!!groups.length}
                      onChange={(e) => setMinutes(e.target.value)}
                    />
                  </label>
                  <Button
                    variant="outline"
                    disabled={
                      act.busy ||
                      !!groups.length ||
                      !Number.isInteger(+minutes) ||
                      +minutes < 1 ||
                      +minutes > 1440
                    }
                    onClick={() =>
                      act.run(async () => {
                        const gate = plan.requirements?.gate || data.gate;
                        if (!gate) {
                          gatePicker();
                          return;
                        }
                        const result = await api<{ groups: string[] }>(
                          base + "/share",
                          "POST",
                          {
                            mode,
                            gate,
                            deadline: new Date(
                              Date.now() + +minutes * 60000,
                            ).toISOString(),
                          },
                        );
                        setGroups(result.groups);
                        await reload();
                      })
                    }
                  >
                    Create shared carts
                  </Button>
                  <small>
                    One campus cart per restaurant. When time runs out, pay
                    within {data.payment_minutes} minutes or a{" "}
                    {money(data.penalty)} fee applies next time.
                  </small>
                  {groups.map((g, i) => (
                    <Link
                      className="underline"
                      key={g}
                      href={"/groups?id=" + g}
                    >
                      Open shared cart {i + 1}
                    </Link>
                  ))}
                </Card>
              )}
            </MessageScrollerContent>
          </MessageScrollerViewport>
          <MessageScrollerButton />
        </MessageScroller>
      </MessageScrollerProvider>
      <PromptInput
        className="chat-composer"
        onSubmit={({ text }) => submit(text)}
      >
        <PromptInputBody>
          <PromptInputTextarea
            aria-label="Message Chat to Cart"
            placeholder="Ask for food or change your order…"
            disabled={act.busy}
          />
        </PromptInputBody>
        <PromptInputFooter>
          {sid && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => location.assign("/chat")}
            >
              New chat
            </Button>
          )}
          <PromptInputSubmit
            className="ml-auto"
            aria-label="Send message"
            disabled={act.busy}
            status={act.busy ? "submitted" : "ready"}
          >
            {!act.busy && <ArrowUp />}
          </PromptInputSubmit>
        </PromptInputFooter>
      </PromptInput>
      <Dialog
        open={!!category}
        onOpenChange={(v) => {
          if (!v) setCategory("");
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Swap {category}</DialogTitle>
            <DialogDescription>
              Totals include updated fees and discounts.
            </DialogDescription>
          </DialogHeader>
          {!swaps.length && (
            <p>No other dishes match this selection and budget.</p>
          )}
          {swaps.map((s) => (
            <Button
              key={s.id}
              variant="outline"
              disabled={s.over_budget}
              onClick={() => act.run(() => choose(category, s.id))}
            >
              {s.name} · {money(s.updated_total)}{" "}
              {s.over_budget ? "(over budget)" : ""}
            </Button>
          ))}
        </DialogContent>
      </Dialog>
      <Dialog
        open={!!bill}
        onOpenChange={(v) => {
          if (!v) setBill(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Review payment</DialogTitle>
            <DialogDescription>
              Simulated payment for your campus order.
            </DialogDescription>
          </DialogHeader>
          {bill && (
            <>
              <p>Meal total {money(bill.total)}</p>
              {bill.penalties.map((p) => (
                <p key={p.source}>Previous cancellation · {money(p.amount)}</p>
              ))}
              <Button
                disabled={act.busy}
                onClick={() =>
                  act.run(async () => {
                    const quantities: Record<string, number> = {};
                    for (const g of bill.groups)
                      for (const i of g.items)
                        quantities[i.id] = (quantities[i.id] || 0) + i.quantity;
                    try {
                      await api(base + "/checkout", "POST", {
                        mode,
                        accepted_total: bill.payable,
                        item_quantities: quantities,
                        success: true,
                      });
                      await reload();
                      location.assign("/orders");
                    } finally {
                      setBill(null);
                    }
                  })
                }
              >
                Confirm mock payment · {money(bill.payable)}
              </Button>
            </>
          )}
        </DialogContent>
      </Dialog>
    </section>
  );
}
