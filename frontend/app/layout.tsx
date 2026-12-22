"use client";
import "./globals.css";
import "./campus.css";
import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { MapPin, ChevronDown, UserRound, Store } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  CampusContext,
  when,
  request,
  type Api,
  type Campus,
} from "@/lib/campus";
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [token, setToken] = useState("");
  const [data, setData] = useState<Campus | null>(null);
  const [operators, setOps] = useState<{ id: string; name: string }[]>([]);
  const [preview, setPreview] = useState<{ label: string; token: string }[]>(
    [],
  );
  const [client, setClient] = useState<SupabaseClient | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [picker, setPicker] = useState<boolean | null>(null);
  const [account, setAccount] = useState(false);
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    let active = true;
    let unsubscribe = () => {};
    (async () => {
      const fixtures = await fetch("/gateway/preview", { cache: "no-store" });
      if (fixtures.ok) {
        const roles = await fixtures.json();
        if (!active) return;
        setPreview(roles);
        const role =
          roles.find(
            (r: { label: string }) =>
              r.label === sessionStorage.getItem("preview-role"),
          ) || roles[0];
        setToken(role.token);
      } else {
        const config = await request<{ url: string; key: string }>(
          "/campus/auth-config",
          "",
        );
        if (!active) return;
        const auth = createClient(config.url, config.key, {
          auth: { flowType: "pkce" },
        });
        setClient(auth);
        const { data } = auth.auth.onAuthStateChange((_, session) =>
          setToken(session?.access_token || ""),
        );
        unsubscribe = () => data.subscription.unsubscribe();
      }
      setReady(true);
    })().catch((e) => {
      if (active) {
        setReady(true);
        setError(e.message);
      }
    });
    return () => {
      active = false;
      unsubscribe();
    };
  }, []);
  const api: Api = useCallback(
    (path, method, body) => request(path, token, method, body),
    [token],
  );
  const reload = useCallback(async () => {
    if (!token) return;
    const ws = await api<{ restaurants: { id: string; name: string }[] }>(
      "/campus/workspace",
    );
    setOps(ws.restaurants);
    try {
      setData(await api<Campus>("/campus/discover"));
    } catch (e) {
      if (!ws.restaurants.length) throw e;
      setData(null);
    }
  }, [api, token]);
  useEffect(() => {
    if (token)
      void Promise.resolve()
        .then(reload)
        .then(() => setError(""))
        .catch((e) => setError(e.message));
  }, [reload, token]);
  // Keep checkout visible when a student leaves the cart to browse the menu.
  // The cart page refreshes its own list more frequently.
  const studentId = data?.account;
  useEffect(() => {
    if (!studentId || path === "/groups") return;
    let active = true;
    async function refreshGroups() {
      try {
        const groups = await api<Campus["groups"]>("/campus/groups");
        if (active)
          setData((current) =>
            current && current.account === studentId
              ? { ...current, groups }
              : current,
          );
      } catch {
        // Keep the last successful snapshot and retry on the next poll.
      }
    }
    void refreshGroups();
    const timer = setInterval(refreshGroups, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [studentId, api, path]);
  async function resetPreview() {
    if (
      !confirm(
        "Reset the local demo? This starts a fresh presentation database for everyone in this preview.",
      )
    )
      return;
    setResetting(true);
    try {
      await api("/preview/reset", "POST");
      for (let attempt = 0; attempt < 60; attempt++) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        const roles = await request<{ token: string }[]>("/preview", "").catch(
          () => [],
        );
        if (roles.length && roles.every((r) => r.token !== token)) {
          sessionStorage.removeItem("gate-dismissed");
          location.assign("/");
          return;
        }
      }
      throw Error("Preview is restarting. Reload to reconnect.");
    } catch (e) {
      setError((e as Error).message);
      setAccount(false);
    } finally {
      setResetting(false);
    }
  }
  const nav = [
    ["/", "Discover"],
    ["/groups", "Shared carts"],
    ["/bids", "Campus Bids"],
    ["/chat", "Chat to Cart"],
    ["/orders", "Orders"],
  ];
  return (
    <html lang="en">
      <head>
        <title>Swiggy Campus</title>
      </head>
      <body>
        <header className="mast">
          <div className="mast-inner">
            <Link className="wordmark" href="/">
              <img src="/media/swiggy.svg" alt="" width="36" height="36" />
              Swiggy Campus
            </Link>
            {data && (
              <Button
                variant="ghost"
                className="gate"
                onClick={() => setPicker(true)}
              >
                <MapPin size={17} />
                <span>
                  {data.gates.find((g) => g.id === data.gate)?.gate_name ||
                    "Choose gate"}
                  <small>{data.college}</small>
                </span>
                <ChevronDown size={14} />
              </Button>
            )}
            <nav className="mainnav">
              {nav.map(([href, label]) => (
                <Button
                  key={href}
                  variant="ghost"
                  className={path === href ? "active" : ""}
                  asChild
                >
                  <Link
                    href={href}
                    aria-current={path === href ? "page" : undefined}
                  >
                    {label}
                  </Link>
                </Button>
              ))}
            </nav>
            <Button
              variant="outline"
              size="icon"
              aria-label="Account and restaurant workspace"
              onClick={() => setAccount(true)}
            >
              <UserRound />
            </Button>
          </div>
        </header>
        <main className="canvas">
          {error && (
            <div role="alert" className="error">
              {error}{" "}
              <Button variant="outline" onClick={() => location.reload()}>
                Retry
              </Button>
            </div>
          )}
          {!ready || (token && !data && !operators.length && !error) ? (
            <p role="status">Loading your campusâ€¦</p>
          ) : !token ? (
            <section className="signin">
              <h1>Food for your campus.</h1>
              <p>Sign in with your college email to choose a pickup gate.</p>
              <Button
                disabled={!client}
                onClick={async () => {
                  const result = await client?.auth.signInWithOAuth({
                    provider: "google",
                    options: {
                      redirectTo:
                        location.origin + location.pathname + location.search,
                      queryParams: { prompt: "select_account" },
                    },
                  });
                  if (result?.error) setError(result.error.message);
                }}
              >
                Continue with Google
              </Button>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (client) {
                    const { error } = await client.auth.signInWithOtp({
                      email,
                      options: { emailRedirectTo: location.href },
                    });
                    if (error) setError(error.message);
                    else setSent(true);
                  }
                }}
              >
                <Input
                  type="email"
                  required
                  placeholder="College email address"
                  aria-label="College email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
                <Button>Send sign-in link</Button>
              </form>
              {sent && <p>Check your inbox for your sign-in link.</p>}
            </section>
          ) : (
            <CampusContext.Provider
              value={{
                api,
                token,
                data,
                reload,
                operators,
                gatePicker: () => setPicker(true),
              }}
            >
              {path !== "/groups" &&
                data?.groups
                  .filter(
                    (g) =>
                      g.payment === "pending" &&
                      g.status === "locked" &&
                      g.pay_until,
                  )
                  .map((g) => (
                    <div
                      key={g.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-orange-50 p-4"
                      role="status"
                    >
                      <b>
                        {g.name} · Pay your share by {when(g.pay_until!)}
                      </b>
                      <Button asChild>
                        <Link href={"/groups?id=" + g.id}>View checkout</Link>
                      </Button>
                    </div>
                  ))}
              {data || path === "/operator" ? (
                <Suspense fallback={<p>Loading…</p>}>{children}</Suspense>
              ) : (
                <Button asChild>
                  <Link href="/operator">Open restaurant workspace</Link>
                </Button>
              )}
            </CampusContext.Provider>
          )}
        </main>
        <Dialog
          open={
            picker ??
            Boolean(
              data &&
              !data.gate &&
              path === "/" &&
              !sessionStorage.getItem("gate-dismissed"),
            )
          }
          onOpenChange={(v) => {
            setPicker(v);
            if (!v) sessionStorage.setItem("gate-dismissed", "1");
          }}
        >
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Where do you collect food?</DialogTitle>
              <DialogDescription>
                {data?.college} Â· Select your usual campus gate.
              </DialogDescription>
            </DialogHeader>
            {data?.gates.map((g) => (
              <Button
                key={g.id}
                variant={g.id === data.gate ? "default" : "outline"}
                onClick={async () => {
                  try {
                    await api("/campus/gate/" + g.id, "PUT");
                    await reload();
                    setPicker(false);
                  } catch (e) {
                    setError((e as Error).message);
                  }
                }}
              >
                <MapPin />
                {g.gate_name}
              </Button>
            ))}
            {!data?.gates.length && (
              <p>Pickup setup is pending for this campus.</p>
            )}
          </DialogContent>
        </Dialog>
        <Dialog open={account} onOpenChange={setAccount}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Your account</DialogTitle>
              <DialogDescription>
                {preview.length ? "Local demo accounts" : "Campus account"}
              </DialogDescription>
            </DialogHeader>
            {preview.map((p) => (
              <Button
                key={p.label}
                variant="outline"
                onClick={() => {
                  sessionStorage.setItem("preview-role", p.label);
                  setAccount(false);
                  location.assign(p.label === "Restaurant" ? "/operator" : "/");
                }}
              >
                {p.label}
              </Button>
            ))}
            {preview.length > 0 && (
              <Button
                variant="outline"
                disabled={resetting}
                onClick={resetPreview}
              >
                {resetting ? "Refreshing demoâ€¦" : "Reset demo scenarios"}
              </Button>
            )}
            {operators.length > 0 && (
              <Button
                onClick={() => {
                  setAccount(false);
                  router.push("/operator");
                }}
              >
                <Store />
                Restaurant workspace
              </Button>
            )}
            {client && token && (
              <Button
                onClick={() =>
                  void client.auth.signOut().then(() => location.assign("/"))
                }
              >
                Sign out
              </Button>
            )}
          </DialogContent>
        </Dialog>
      </body>
    </html>
  );
}
