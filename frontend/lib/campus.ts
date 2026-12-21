"use client";
import {
  createContext,
  useContext,
  useCallback,
  useEffect,
  useState,
} from "react";

export interface Place {
  id: string;
  name: string;
  minimum_order: number;
  eta: number;
  image?: string;
  alt?: string;
  credit?: string;
  license?: string;
  source?: string;
}
export interface Dish {
  id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  price: number;
  tags: string[];
  diet: string;
  allergens: string[];
  servings: number;
  rating: number;
  image?: string;
}
export interface Group {
  id: string;
  creator_id: string;
  restaurant_id: string;
  name: string;
  deadline: string;
  delivery_gate: string;
  status: string;
  joined: boolean;
  members: number;
  payment: string | null;
  pay_until: string | null;
  reason: string | null;
}
export interface Campus {
  payment_minutes: number;
  penalty: number;
  photos?: {
    item: string;
    alt: string;
    source: string;
    credit: string;
    license: string;
  }[];
  college: string;
  account: string;
  gate: string | null;
  gates: { id: string; gate_name: string }[];
  restaurants: Place[];
  items: Dish[];
  groups: Group[];
  prompts: { prompt: string; requirements: Record<string, unknown> }[];
  orders: {
    id: string;
    session: string;
    gate: string;
    bill: Pick<Bill, "payable" | "groups">;
  }[];
}
export interface Pool {
  id: string;
  college: string;
  gate: string;
  cuisine: string;
  dishes: string[];
  diet: string;
  budget: number;
  students: number;
  meals: number;
  starts: string;
  ends: string;
  live_offers: number;
}
export interface Bid {
  id: string;
  pool: string;
  restaurant: string;
  restaurant_name: string;
  meal: {
    name: string;
    description: string;
    portions: string[];
    original_price: number;
    delivery: string;
  };
  tiers: { minimum: number; price: number }[];
  estimate: {
    price: number | null;
    remaining: number;
    next: { price: number } | null;
  };
  capacity: number;
  locked_meals: number;
  status: string;
  price: number;
  deadline: string;
  pay_until: string;
}
export interface Commitment {
  id: string;
  bid: string;
  pool: string;
  status: string;
  quantity: number;
  maximum: number;
}
export interface Bill {
  total: number;
  remaining: number;
  payable: number;
  per_person: number;
  eta: number;
  rating: number;
  penalties: { source: string; amount: number }[];
  groups: {
    restaurant: string;
    name: string;
    items: {
      id: string;
      name: string;
      quantity: number;
      servings: number;
      category: string;
      price: number;
    }[];
    delivery: number;
    packaging: number;
    tax: number;
    discount: number;
    total: number;
  }[];
}
export interface Plan {
  id: string;
  requirements: {
    people?: number;
    gate?: string;
    categories?: { name: string; budget?: number }[];
  };
  messages: { user: string; reply: string | string[] }[];
  selection: Record<string, unknown>;
  question?: string;
  minimum_feasible: number;
  budget: number;
  suggestion?: string;
  carts: Record<string, Bill>;
  sections: Record<
    string,
    {
      id: string;
      name: string;
      price: number;
      restaurant: string;
      quantity: number;
    }[]
  >;
}
export const money = (v: number | string) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(v));
export const when = (s: string) =>
  new Date(s).toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
  });
export async function request<T>(
  path: string,
  token: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const res = await fetch("/gateway" + path, {
    method,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Request failed (" + res.status + "). Please try again.",
    );
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
export type Api = <T>(
  path: string,
  method?: string,
  body?: unknown,
) => Promise<T>;
export const CampusContext = createContext<{
  data: Campus | null;
  api: Api;
  token: string;
  reload: () => Promise<void>;
  operators: { id: string; name: string }[];
  gatePicker: () => void;
} | null>(null);
export function useCampus() {
  const ctx = useContext(CampusContext);
  if (!ctx) throw Error("Missing campus context");
  return ctx;
}
export function useResource<T>(path: string | null, interval = 0) {
  const { api } = useCampus();
  const [result, set] = useState<{ path: string; value: T } | null>(null);
  const [error, fail] = useState("");
  const load = useCallback(async () => {
    if (path) {
      try {
        set({ path, value: await api<T>(path) });
        fail("");
      } catch (e) {
        fail((e as Error).message);
      }
    }
  }, [api, path]);
  useEffect(() => {
    void Promise.resolve().then(load);
    if (interval) {
      const timer = setInterval(load, interval);
      return () => clearInterval(timer);
    }
  }, [load, interval]);
  return {
    value: result && result.path === path ? result.value : null,
    error,
    load,
  };
}
export function useAction() {
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  async function run(f: () => Promise<void>) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await f();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return { error, busy, run };
}
