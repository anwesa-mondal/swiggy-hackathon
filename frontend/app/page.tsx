"use client";
import Link from "next/link";
import { useState } from "react";
import {
  ArrowUpRight,
  ShoppingBag,
  MessagesSquare,
  Flame,
  Search,
  Clock3,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import { Card } from "@/components/ui/card";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { Badge } from "@/components/ui/badge";
import { useCampus, money } from "@/lib/campus";
export default function Home() {
  const { data } = useCampus();
  const [query, search] = useState("");
  const [category, selectCategory] = useState("");
  const [sort, setSort] = useState("recommended");
  if (!data) return null;
  const group = data.groups.find((g) => g.status === "open");
  const categories = [...new Set(data.items.flatMap((i) => i.tags))];
  const dishesFor = (id: string) =>
    data.items.filter((i) => i.restaurant_id === id);
  const startPrice = (id: string) =>
    Math.min(...dishesFor(id).map((i) => Number(i.price)));
  const restaurants = data.restaurants
    .filter((r) =>
      (
        r.name +
        " " +
        data.items
          .filter((i) => i.restaurant_id === r.id)
          .map((i) => i.name + " " + i.tags.join(" "))
          .join(" ")
      )
        .toLowerCase()
        .includes(query.toLowerCase()),
    )
    .filter(
      (r) =>
        !category || dishesFor(r.id).some((i) => i.tags.includes(category)),
    )
    .sort((a, b) =>
      sort === "eta"
        ? a.eta - b.eta
        : sort === "price"
          ? startPrice(a.id) - startPrice(b.id)
          : Number(Boolean(b.image)) - Number(Boolean(a.image)),
    );
  return (
    <div className="page discovery">
      <section className="campus-tools">
        <header>
          <p className="campus-kicker">{data.college}</p>
          <h1>Campus food delivery</h1>
        </header>
        <div className="tiles">
          {[
            {
              name: group ? "Join shared cart" : "Shared carts",
              text: group
                ? group.name + " · " + group.delivery_gate
                : "Split an order with classmates",
              url: group ? "/groups?id=" + group.id : "/groups",
              icon: ShoppingBag,
            },
            {
              name: "Compare meal offers",
              text: "Lock a meal and unlock a lower price",
              url: "/bids",
              icon: Flame,
            },
            {
              name: "Plan a group meal",
              text: "Plan the whole meal within budget",
              url: "/chat",
              icon: MessagesSquare,
            },
          ].map((f) => (
            <Link key={f.url} className="feature" href={f.url}>
              <div className="between">
                <f.icon size={23} />
                <ArrowUpRight size={16} />
              </div>
              <strong>{f.name}</strong>
              <span className="meta">{f.text}</span>
            </Link>
          ))}
        </div>
      </section>
      <section className="browse-cuisines" aria-label="Browse by cuisine">
        <h2>Browse by cuisine</h2>
        <div className="cuisine-rail">
          {categories.map((tag) => {
            const item = data.items.find(
              (i) => i.tags.includes(tag) && i.image,
            );
            return (
              <Button
                key={tag}
                variant="ghost"
                className="cuisine-choice"
                aria-pressed={category === tag}
                onClick={() => selectCategory(category === tag ? "" : tag)}
              >
                {item && (
                  <img
                    src={item.image}
                    alt=""
                    loading="lazy"
                    onError={(e) => {
                      e.currentTarget.hidden = true;
                    }}
                  />
                )}
                <span>{tag}</span>
              </Button>
            );
          })}
        </div>
      </section>
      <section className="stack">
        <div className="between">
          <h2>{query ? "Search results" : "Restaurants on campus"}</h2>
          <span className="meta">
            {restaurants.length} restaurants · Demo menu &amp; prices
          </span>
        </div>
        <div className="browse-controls">
          <InputGroup className="restaurant-search">
            <InputGroupInput
              type="search"
              aria-label="Search restaurants or dishes"
              placeholder="Search restaurants or dishes"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
            <InputGroupAddon align="inline-start">
              <Search aria-hidden="true" size={18} />
            </InputGroupAddon>
          </InputGroup>
          <NativeSelect
            aria-label="Sort restaurants"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <NativeSelectOption value="recommended">
              Recommended
            </NativeSelectOption>
            <NativeSelectOption value="eta">
              Fastest delivery
            </NativeSelectOption>
            <NativeSelectOption value="price">
              Lowest starting price
            </NativeSelectOption>
          </NativeSelect>
          {category && (
            <Button variant="outline" onClick={() => selectCategory("")}>
              {category} ×
            </Button>
          )}
        </div>
        <div className="cards">
          {restaurants.map((r) => (
            <Card className="restaurant" key={r.id}>
              <Link href={"/menu?id=" + r.id}>
                {r.image ? (
                  <div className="photo-box">
                    <img
                      className="food-photo"
                      src={r.image}
                      alt={r.alt}
                      onError={(e) => {
                        e.currentTarget.hidden = true;
                      }}
                    />
                  </div>
                ) : (
                  <div className="photo-box initial">
                    {r.name
                      .split(" ")
                      .slice(0, 2)
                      .map((s) => s[0])
                      .join("")}
                  </div>
                )}
                <div className="details">
                  <h3>{r.name}</h3>
                  <span className="meta">
                    {[
                      ...new Set(
                        data.items
                          .filter((i) => i.restaurant_id === r.id)
                          .flatMap((i) => i.tags),
                      ),
                    ].join(" · ")}
                  </span>
                  <div className="between">
                    <Badge variant="secondary">
                      <Clock3 />
                      {r.eta} min
                    </Badge>
                    <span className="meta">
                      From{" "}
                      {money(
                        Math.min(
                          ...data.items
                            .filter((i) => i.restaurant_id === r.id)
                            .map((i) => i.price),
                        ),
                      )}
                    </span>
                  </div>
                </div>
              </Link>
            </Card>
          ))}
        </div>
        {!restaurants.length && <p>No matching restaurants or dishes.</p>}
      </section>
    </div>
  );
}
