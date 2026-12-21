from collections import defaultdict

from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError


def allocate_fee_paise(
    food_subtotals_paise: dict[str, int],
    total_fee_paise: int,
    allocation_method: str,
) -> dict[str, int]:
    """Allocate total_fee_paise across students using integer paise math so shares sum exactly."""
    students = sorted(food_subtotals_paise.keys())
    if not students:
        return {}
    if total_fee_paise <= 0:
        return {sid: 0 for sid in students}

    if allocation_method == "equal":
        n = len(students)
        base, remainder = divmod(total_fee_paise, n)
        shares = {sid: base for sid in students}
        for sid in students[:remainder]:
            shares[sid] += 1
        return shares

    if allocation_method == "proportional":
        total_food = sum(food_subtotals_paise.values())
        if total_food <= 0:
            return allocate_fee_paise(food_subtotals_paise, total_fee_paise, "equal")

        shares: dict[str, int] = {}
        remainders: list[tuple[int, str]] = []
        allocated = 0
        for sid in students:
            numerator = food_subtotals_paise[sid] * total_fee_paise
            share = numerator // total_food
            rem = numerator % total_food
            shares[sid] = share
            remainders.append((rem, sid))
            allocated += share

        leftover = total_fee_paise - allocated
        # Distribute leftover paise deterministically by largest remainder, then student_id
        remainders.sort(key=lambda pair: (-pair[0], pair[1]))
        for _, sid in remainders[:leftover]:
            shares[sid] += 1
        return shares

    raise ValidationError(f"Unsupported allocation method: {allocation_method}")


def _compute_food_subtotals_paise(
    db: Client, group_order_id: str, restaurant_id: str
) -> dict[str, int]:
    cart_resp = (
        db.table("cart_items")
        .select("student_id, menu_item_id, quantity")
        .eq("group_order_id", group_order_id)
        .execute()
    )
    menu_resp = (
        db.table("menu_items")
        .select("id, price")
        .eq("restaurant_id", restaurant_id)
        .execute()
    )
    prices_paise = {
        row["id"]: int(round(float(row["price"]) * 100))
        for row in (menu_resp.data or [])
    }

    subtotals: dict[str, int] = defaultdict(int)
    for item in cart_resp.data or []:
        unit_paise = prices_paise.get(item["menu_item_id"], 0)
        subtotals[str(item["student_id"])] += unit_paise * int(item["quantity"])
    return dict(subtotals)


def calculate_and_allocate_charges(
    db: Client,
    delivery_id: str,
    total_delivery_fee: float,
    allocation_method: str = "proportional",
) -> dict:
    delivery_resp = (
        db.table("deliveries")
        .select("*")
        .eq("id", delivery_id)
        .maybe_single()
        .execute()
    )
    if delivery_resp is None or delivery_resp.data is None:
        raise NotFoundError("Delivery not found")
    delivery = delivery_resp.data

    group_resp = (
        db.table("group_orders")
        .select("id, restaurant_id")
        .eq("id", delivery["group_order_id"])
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group order not found")
    group = group_resp.data

    subtotals_paise = _compute_food_subtotals_paise(
        db, group["id"], group["restaurant_id"]
    )
    total_fee_paise = int(round(float(total_delivery_fee) * 100))
    shares_paise = allocate_fee_paise(
        subtotals_paise, total_fee_paise, allocation_method
    )

    rounded_total_fee = round(total_fee_paise / 100.0, 2)
    db.table("deliveries").update({"delivery_fee": rounded_total_fee}).eq(
        "id", delivery_id
    ).execute()

    db.table("delivery_charges").upsert(
        {
            "delivery_id": delivery_id,
            "group_order_id": group["id"],
            "total_delivery_fee": rounded_total_fee,
            "allocation_method": allocation_method,
        },
        on_conflict="delivery_id",
    ).execute()

    existing_contrib_resp = (
        db.table("contributions")
        .select("student_id, payment_status")
        .eq("group_order_id", group["id"])
        .execute()
    )
    existing_status = {
        str(row["student_id"]): row["payment_status"]
        for row in (existing_contrib_resp.data or [])
    }

    breakdown: list[dict] = []
    for sid in sorted(subtotals_paise.keys()):
        food_paise = subtotals_paise[sid]
        share_paise = shares_paise.get(sid, 0)
        total_amount = round((food_paise + share_paise) / 100.0, 2)
        db.table("contributions").upsert(
            {
                "group_order_id": group["id"],
                "student_id": sid,
                "amount": total_amount,
                "payment_status": existing_status.get(sid, "pending"),
            },
            on_conflict="group_order_id,student_id",
        ).execute()
        breakdown.append(
            {
                "student_id": sid,
                "food_subtotal": round(food_paise / 100.0, 2),
                "delivery_fee_share": round(share_paise / 100.0, 2),
                "total_contribution": total_amount,
            }
        )

    return {
        "delivery_id": delivery_id,
        "group_order_id": group["id"],
        "total_delivery_fee": rounded_total_fee,
        "allocation_method": allocation_method,
        "breakdown": breakdown,
    }


def get_group_charges(
    db: Client, group_id: str, user_id: str, is_admin: bool = False
) -> dict:
    group_resp = (
        db.table("group_orders")
        .select("id, creator_id, restaurant_id")
        .eq("id", group_id)
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group not found")
    group = group_resp.data

    if not is_admin and str(group["creator_id"]) != user_id:
        member_resp = (
            db.table("group_members")
            .select("id")
            .eq("group_order_id", group_id)
            .eq("student_id", user_id)
            .maybe_single()
            .execute()
        )
        if member_resp is None or member_resp.data is None:
            raise ForbiddenError("Only group members can view delivery charges")

    charge_resp = (
        db.table("delivery_charges")
        .select("*")
        .eq("group_order_id", group_id)
        .maybe_single()
        .execute()
    )
    if charge_resp is None or charge_resp.data is None:
        raise NotFoundError("Delivery charges have not been calculated for this group")
    charge = charge_resp.data

    subtotals_paise = _compute_food_subtotals_paise(
        db, group_id, group["restaurant_id"]
    )
    total_fee_paise = int(round(float(charge["total_delivery_fee"]) * 100))
    shares_paise = allocate_fee_paise(
        subtotals_paise, total_fee_paise, charge["allocation_method"]
    )

    breakdown = [
        {
            "student_id": sid,
            "food_subtotal": round(subtotals_paise[sid] / 100.0, 2),
            "delivery_fee_share": round(shares_paise.get(sid, 0) / 100.0, 2),
            "total_contribution": round(
                (subtotals_paise[sid] + shares_paise.get(sid, 0)) / 100.0, 2
            ),
        }
        for sid in sorted(subtotals_paise.keys())
    ]

    return {
        "delivery_id": charge["delivery_id"],
        "group_order_id": group_id,
        "total_delivery_fee": float(charge["total_delivery_fee"]),
        "allocation_method": charge["allocation_method"],
        "breakdown": breakdown,
    }
