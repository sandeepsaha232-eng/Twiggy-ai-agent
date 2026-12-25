"""Read-only exact selection of distinct dishes from the eligible catalogue."""

from dataclasses import dataclass
from itertools import product

from sqlalchemy import select

from . import commerce as c
from .models import Dish, DishNutrition, DishStock, Restaurant, RestaurantCharges

@dataclass(frozen=True)
class Candidate:
    dish: dict
    price: int
    limit: int
    nutrition: DishNutrition | None


def plan_meal(db, user, request):
    policy = c.policy(db, user)
    rules = policy.rules if policy else {}
    budget = min(c.paise(request.budget), user.budget_paise)
    if rules.get("max_total") is not None:
        budget = min(budget, c.paise(rules["max_total"]))

    rows = db.execute(
        select(Restaurant, Dish, DishNutrition, DishStock)
        .join(Dish, Dish.restaurant_id == Restaurant.id)
        .outerjoin(DishNutrition, DishNutrition.dish_id == Dish.id)
        .outerjoin(DishStock, DishStock.dish_id == Dish.id)
        .where(Restaurant.is_open)
        .order_by(Dish.id)
    )
    choices = []
    missing_nutrition = 0
    for restaurant, dish, nutrition, stock in rows:
        if (restaurant.city.casefold() != user.city.casefold() or not c.restaurant_is_open(restaurant)
                or (stock and stock.remaining < 1)):
            continue
        if dish.price_paise > budget or not c.dish_matches(
            user, restaurant, dish, diet=rules.get("diet"), allergens=rules.get("allergens"),
            max_eta=rules.get("max_eta"), exclude_ingredients=rules.get("exclude_ingredients"),
        ):
            continue
        if request.objective == "protein" and (nutrition is None or nutrition.protein_mg is None):
            missing_nutrition += 1
            continue
        choices.append(Candidate(c.dish_view(user, restaurant, dish), dish.price_paise,
                                 stock.remaining if stock else 99, nutrition))
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    if request.objective in {"cover", "variety", "courses", "protein_calories"}:
        return constrained_plan(db, request, choices, charges, budget)
    if charges.keys() & {candidate.dish["restaurant_id"] for candidate in choices}:
        c.fail("PLAN_REQUIRES_CHARGE_AWARE_OBJECTIVE", "This meal objective is available for catalogues without additional charges.")

    # For each reachable (cost, count), retain the highest additive score.
    # Iterating counts downward prevents taking a dish twice.
    states = [{0: (0, ())}] + [{} for _ in range(min(request.max_dishes, len(choices)))]
    for index, candidate in enumerate(choices):
        price = candidate.price
        score = candidate.nutrition.protein_mg if request.objective == "protein" else c.paise(candidate.dish["rating"]) if request.objective == "rating" else 0
        for count in range(min(index + 1, len(states) - 1), 0, -1):
            for cost, (current_score, picks) in states[count - 1].items():
                new_cost = cost + price
                if new_cost > budget:
                    continue
                new_score = current_score + score
                previous = states[count].get(new_cost)
                if previous is None or previous[0] < new_score:
                    states[count][new_cost] = (new_score, picks + (index,))
        if sum(map(len, states)) > 150_000:
            c.fail("PLAN_TOO_LARGE", "Narrow your request before running an exact meal search.")

    def eligible():
        for plans in states[request.min_dishes:]:
            for cost, (score, picks) in plans.items():
                if request.objective == "exact" and cost != c.paise(request.budget):
                    continue
                yield cost, score, picks

    def preference(plan):
        cost, score, picks = plan
        return (cost if request.objective == "closest" else score, -cost, -len(picks))

    best = max(eligible(), key=preference, default=None)
    note = "Prices are synthetic catalogue subtotals before optional coupons. No additional fees are configured."
    if best is None:
        return {"found": False, "items": [], "total_paise": None, "protein_g": None,
                "missing_nutrition": missing_nutrition, "note": note}

    cost, _, picks = best
    selected = [{**choices[i].dish, "quantity": 1} for i in picks]
    proteins = [choices[i].nutrition.protein_mg if choices[i].nutrition else None for i in picks]
    return {"found": True, "items": selected, "total_paise": cost,
            "protein_g": sum(proteins) / 1000 if None not in proteins else None,
            "missing_nutrition": missing_nutrition, "note": note}


def constrained_plan(db, request, choices, charges, budget):
    """Bounded exhaustive search. Exceeding the bound produces an explicit error."""
    objective = request.objective
    missing = 0
    if objective in {"cover", "protein_calories", "courses"}:
        required = {"cover": ("serving_millis",), "protein_calories": ("protein_mg", "calories"),
                    "courses": ("course",)}[objective]
        complete = [candidate for candidate in choices if candidate.nutrition and
                    all(getattr(candidate.nutrition, key) is not None for key in required)]
        missing = len(choices) - len(complete)
        choices = complete
    best = None
    visited = 0

    def check_limit():
        nonlocal visited
        visited += 1
        if visited > 150_000:
            c.fail("PLAN_TOO_LARGE", "Narrow your request before running an exact meal search.")

    def consider(selection, count):
        nonlocal best
        check_limit()
        total = c.payable(db, [(item.dish["restaurant_id"], item.price, n) for item, n in selection],
                          charges=charges)["total"]
        if total <= budget:
            priority = (-count, total) if objective == "variety" else (count, total) if objective == "cover" else (total, count)
            if best is None or priority < best[0]:
                best = priority, total, tuple(selection)

    if objective == "courses":
        courses = ("starter", "main", "dessert", "beverage")
        grouped = {course: [] for course in courses}
        for candidate in choices:
            grouped[candidate.nutrition.course].append(candidate)
        for combination in product(*(grouped[course] for course in courses)):
            consider([(candidate, 1) for candidate in combination], len(courses))
    else:
        if len(choices) > 250:
            c.fail("PLAN_TOO_LARGE", "Narrow your request before running an exact meal search.")
        choices.sort(key=lambda candidate: candidate.price)
        picks = []
        if objective == "cover":
            target = request.servings * 1000
        elif objective == "protein_calories":
            target = request.min_protein_g * 1000
        else:
            target = 0

        def search(start, count, subtotal, progress, calories):
            check_limit()
            if objective == "variety":
                if count and (best is None or count >= -best[0][0]):
                    consider(picks, count)
            elif progress >= target:
                consider(picks, count)
                return
            if count >= request.max_dishes:
                return
            if objective == "cover" and best is not None and count >= best[0][0]:
                return
            for index in range(start, len(choices)):
                candidate = choices[index]
                if subtotal + candidate.price > budget:
                    break
                if objective == "protein_calories" and best is not None and subtotal + candidate.price > best[1]:
                    break
                cap = min(candidate.limit, request.max_dishes - count, (budget - subtotal) // candidate.price)
                for amount in range(1, (1 if objective == "variety" else cap) + 1):
                    energy = calories
                    achieved = progress
                    if objective == "cover":
                        achieved += amount * candidate.nutrition.serving_millis
                    elif objective == "protein_calories":
                        achieved += amount * candidate.nutrition.protein_mg
                        energy += amount * candidate.nutrition.calories
                        if energy >= request.calories_below:
                            break
                    picks.append((candidate, amount))
                    search(index + 1, count + amount, subtotal + amount * candidate.price, achieved, energy)
                    picks.pop()

        search(0, 0, 0, 0, 0)
    note = "The price includes configured synthetic charges before optional coupons."
    if best is None:
        return {"found": False, "items": [], "total_paise": None, "missing_nutrition": missing, "note": note}
    _, total, selected = best
    output = {"found": True, "items": [{**item.dish, "quantity": count} for item, count in selected],
              "total_paise": total, "missing_nutrition": missing, "note": note}
    for attr, label, scale in (("protein_mg", "protein_g", 1000), ("calories", "calories", 1),
                               ("serving_millis", "servings", 1000)):
        if all(item.nutrition and getattr(item.nutrition, attr) is not None for item, _ in selected):
            output[label] = sum(getattr(item.nutrition, attr) * count for item, count in selected) / scale
    return output


def split_cart(db, user, people, expected_total):
    """Balance indivisible items by minimizing the range of per-person food value."""
    cart = c.cart_snapshot(db, user, validate=True)
    if expected_total is not None and c.paise(cart["total"]) != c.paise(expected_total):
        c.fail("TOTAL_MISMATCH", "The current cart total does not match the requested split amount.")
    units = sorted([(c.paise(item["price"]), item["id"])
                    for item in cart["items"] for _ in range(item["quantity"])], reverse=True)
    if len(units) < people:
        c.fail("TOO_FEW_ITEMS", "There is fewer than one indivisible item per person.")
    if len(units) > 24:
        c.fail("PLAN_TOO_LARGE", "Split a smaller set of items at one time.")
    sums = [0] * people
    groups = [[] for _ in range(people)]
    best = None
    seen = set()

    def search(index):
        nonlocal best
        if best is not None and best[0] == 0:
            return
        state = (index, tuple(sorted(sums)))
        if state in seen:
            return
        seen.add(state)
        if len(seen) > 150_000:
            c.fail("PLAN_TOO_LARGE", "Split a smaller set of items at one time.")
        if index == len(units):
            if min(sums) > 0:
                spread = max(sums) - min(sums)
                if best is None or spread < best[0]:
                    best = spread, [group.copy() for group in groups], sums.copy()
            return
        price, dish_id = units[index]
        equivalent = set()
        for person in sorted(range(people), key=sums.__getitem__):
            current = sums[person]
            if current in equivalent:
                continue
            equivalent.add(current)
            sums[person] += price
            groups[person].append(dish_id)
            search(index + 1)
            groups[person].pop()
            sums[person] -= price

    search(0)
    spread, allocations, values = best
    return {"allocations": [{"dish_ids": dishes, "food_value_paise": value}
                            for dishes, value in zip(allocations, values, strict=True)],
            "difference_paise": spread, "cart_total_paise": c.paise(cart["total"])}


def improve_coupon(db, user):
    """Quote the highest available discount without raising the cart payable amount."""
    from collections import Counter

    original = c.cart_snapshot(db, user, validate=True)
    if not original["items"]:
        c.fail("EMPTY_CART", "Add items before comparing improvements to a cart.")
    current_total = c.paise(original["total"])
    current_subtotal = c.paise(original["subtotal"])
    current_discount = c.paise(original["discount"])
    offers = c.coupon_catalogue(db)
    maximum_discount = max([10000, *(terms.fixed_discount_paise for terms in offers.values() if terms)])
    add_limit = current_total + maximum_discount - current_subtotal
    rules = original["rules"]
    stocks = {row.dish_id: row.remaining for row in db.scalars(select(DishStock))}
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    existing = Counter({dish["id"]: dish["quantity"] for dish in original["items"]})
    lines = [(dish["restaurant_id"], c.paise(dish["price"]), dish["quantity"]) for dish in original["items"]]
    possible = c.search_restaurants(db, user, limit=None, max_price=c.rupees(add_limit), diet=rules.get("diet"),
                                   max_eta=rules.get("max_eta"), allergens=rules.get("allergens"),
                                   exclude_ingredients=rules.get("exclude_ingredients"))["restaurants"]
    choices = sorted((dish for restaurant in possible for dish in restaurant["matching_dishes"]),
                     key=c.dish_cost_key)
    if len(choices) > 250:
        c.fail("PLAN_TOO_LARGE", "Narrow your request before running an exact offer search.")
    picks = []
    best = (current_discount, -current_total, 0)
    proposal = {"coupon": original["coupon"], "discount_paise": current_discount,
                "subtotal_paise": current_subtotal, "total_paise": current_total,
                "savings_paise": 0, "additions": [], "version": original["version"]}
    visited = 0

    def search(start, added_subtotal, added_count):
        nonlocal visited, best, proposal
        visited += 1
        if visited > 150_000:
            c.fail("PLAN_TOO_LARGE", "Narrow your request before running an exact offer search.")
        price = c.payable(db, lines + [(dish["restaurant_id"], c.paise(dish["price"]), qty) for dish, qty in picks],
                          charges=charges)
        discount, code = max(((c.discount_for(price["subtotal"], code, terms), code)
                              for code, terms in offers.items()), default=(0, None))
        total = price["total"] - discount
        score = discount, -total, -added_count
        if total <= current_total and score > best:
            best = score
            proposal = {"coupon": code, "discount_paise": discount, "subtotal_paise": price["subtotal"],
                        "total_paise": total, "savings_paise": current_total - total,
                        "additions": [{**dish, "quantity": qty} for dish, qty in picks],
                        "version": original["version"]}
        for index in range(start, len(choices)):
            dish = choices[index]
            unit = c.paise(dish["price"])
            if added_subtotal + unit > add_limit:
                break
            cap = min(99, stocks.get(dish["id"], 99)) - existing[dish["id"]]
            for qty in range(1, min(cap, (add_limit - added_subtotal) // unit) + 1):
                picks.append((dish, qty))
                search(index + 1, added_subtotal + qty * unit, added_count + qty)
                picks.pop()

    search(0, 0, 0)
    return proposal


def plan_group_nutrition(db, user, request):
    """Optimize fixed-quantity group baskets in the requested lexicographic order."""
    active = c.policy(db, user)
    rules = active.rules if active else {}
    cap = min(c.paise(request.budget), user.budget_paise, c.paise(rules.get("max_total") or request.budget))
    eta_limit = min(request.max_eta, rules.get("max_eta") or request.max_eta)
    offers = c.coupon_catalogue(db)
    max_discount = max([10000, *(terms.fixed_discount_paise for terms in offers.values() if terms)])
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    choices = []
    rows = db.execute(select(Restaurant, Dish, DishNutrition, DishStock)
                      .join(Dish, Dish.restaurant_id == Restaurant.id)
                      .join(DishNutrition, DishNutrition.dish_id == Dish.id)
                      .outerjoin(DishStock, DishStock.dish_id == Dish.id)
                      .where(Restaurant.is_open, DishNutrition.protein_mg.is_not(None),
                             DishNutrition.course.is_not(None), DishNutrition.serving_millis.is_not(None)).order_by(Dish.id))
    for restaurant, dish, nutrition, stock in rows:
        if (restaurant.city.casefold() != user.city.casefold() or not c.restaurant_is_open(restaurant)
                or (stock and stock.remaining < 1)):
            continue
        if c.dish_matches(user, restaurant, dish, max_eta=eta_limit, diet=rules.get("diet"),
                          allergens=request.allergens + rules.get("allergens", []),
                          exclude_ingredients=rules.get("exclude_ingredients"),
                          max_price=c.rupees(cap + max_discount)):
            choices.append(Candidate(c.dish_view(user, restaurant, dish), dish.price_paise,
                                     min(request.max_per_dish, stock.remaining) if stock else request.max_per_dish,
                                     nutrition))
    if len(choices) > 250:
        c.fail("PLAN_TOO_LARGE", "Narrow your group request to run an exact optimization.")
    choices.sort(key=lambda candidate: (candidate.price, candidate.dish["id"]))
    picked = []
    best = None
    visited = 0
    remaining_capacity = [0] * (len(choices) + 1)
    for index in range(len(choices) - 1, -1, -1):
        remaining_capacity[index] = remaining_capacity[index + 1] + choices[index].limit

    def search(start, count, subtotal, desserts):
        nonlocal visited, best
        visited += 1
        if visited > 150_000:
            c.fail("PLAN_TOO_LARGE", "Narrow your group request to run an exact optimization.")
        remaining = request.items - count
        if remaining > remaining_capacity[start] or len(picked) + remaining < request.min_unique:
            return
        if desserts > request.desserts or desserts + remaining < request.desserts:
            return
        if not remaining:
            if (sum(n for item, n in picked if item.nutrition.protein_mg >= request.high_protein_g * 1000)
                < request.min_high_protein or
                sum(n for item, n in picked if item.dish["diet"] in {"veg", "jain"}) < request.min_vegetarian or
                sum(n for item, n in picked if item.dish["diet"] == "vegan") < request.min_vegan or
                sum(item.nutrition.serving_millis * n for item, n in picked) < request.people * 1000):
                return
            cost = c.payable(db, [(item.dish["restaurant_id"], item.price, n) for item, n in picked], charges=charges)
            discount, coupon = max(((c.discount_for(cost["subtotal"], code, terms), code)
                                    for code, terms in offers.items()), default=(0, None))
            total = cost["total"] - discount
            if total > cap:
                return
            protein = sum(item.nutrition.protein_mg * n for item, n in picked)
            eta = max(item.dish["delivery_eta_minutes"] for item, _ in picked)
            rating = sum(c.paise(item.dish["rating"]) * n for item, n in picked)
            priority = (-protein, total, eta, -rating)
            if best is None or priority < best[0]:
                best = priority, coupon if discount else None, discount, tuple(picked)
            return
        for index in range(start, len(choices)):
            item = choices[index]
            if subtotal + item.price > cap + max_discount:
                break
            max_qty = min(item.limit, remaining, (cap + max_discount - subtotal) // item.price)
            for qty in range(1, max_qty + 1):
                picked.append((item, qty))
                dessert_count = qty if item.nutrition.course == "dessert" else 0
                search(index + 1, count + qty, subtotal + item.price * qty, desserts + dessert_count)
                picked.pop()

    search(0, 0, 0, 0)
    if best is None:
        return {"found": False, "items": [], "high_protein_g": request.high_protein_g}
    (protein, total, delivery_eta, rating), coupon, discount, selection = best
    return {"found": True, "people": request.people, "coupon": coupon, "discount_paise": discount,
            "total_paise": total, "protein_g": -protein / 1000, "delivery_eta_minutes": delivery_eta,
            "average_rating": -rating / (100 * request.items), "high_protein_g": request.high_protein_g,
            "items": [{**item.dish, "quantity": qty, "course": item.nutrition.course,
                       "protein_g": item.nutrition.protein_mg / 1000} for item, qty in selection]}


def distinct_mains(db, user, request):
    """Allocate one unique, verified main per diner and diagnose the budget boundary."""
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    budget = c.paise(request.budget)
    rows = db.execute(select(Restaurant, Dish, DishNutrition, DishStock)
                      .join(Dish, Dish.restaurant_id == Restaurant.id)
                      .join(DishNutrition, DishNutrition.dish_id == Dish.id)
                      .outerjoin(DishStock, DishStock.dish_id == Dish.id)
                      .where(Restaurant.is_open, DishNutrition.course == "main", DishNutrition.serving_millis >= 1000)
                      .order_by(Dish.id)).all()
    eligible = {}
    for index, group in enumerate(request.groups):
        eligible[index] = [
            Candidate(c.dish_view(user, restaurant, dish), dish.price_paise, 1, nutrition)
            for restaurant, dish, nutrition, stock in rows
            if restaurant.city.casefold() == user.city.casefold() and c.restaurant_is_open(restaurant)
            and (stock is None or stock.remaining > 0)
            and c.dish_matches(user, restaurant, dish, diet=group.diet, max_eta=request.max_eta, allergens=group.allergens)
        ]
    groups = sorted(eligible, key=lambda index: len(eligible[index]))
    seats = [index for index in groups for _ in range(request.groups[index].people)]
    if len({item.dish["id"] for candidates in eligible.values() for item in candidates}) < len(seats):
        return {"status": "STRUCTURALLY_INFEASIBLE", "items": []}
    if any(len(eligible[index]) < request.groups[index].people for index in groups):
        return {"status": "STRUCTURALLY_INFEASIBLE", "items": []}

    selected = []
    used = set()
    best = cheapest = None
    visited = 0

    def search(seat, next_index, subtotal, rating, waste):
        nonlocal best, cheapest, visited
        visited += 1
        if visited > 150_000:
            c.fail("PLAN_TOO_LARGE", "Narrow your group request to run an exact allocation.")
        if subtotal > budget and cheapest is not None and subtotal > cheapest[0][0]:
            return
        if seat == len(seats):
            total = c.payable(db, [(item.dish["restaurant_id"], item.price, 1) for item in selected],
                              charges=charges)["total"]
            price_score = (total, -rating, waste)
            if cheapest is None or price_score < cheapest[0]:
                cheapest = price_score, tuple(selected)
            priority = (-rating, waste, total)
            if total <= budget and (best is None or priority < best[0]):
                best = priority, tuple(selected)
            return
        group = seats[seat]
        same_group = seat + 1 < len(seats) and seats[seat + 1] == group
        for index in range(next_index, len(eligible[group])):
            item = eligible[group][index]
            if item.dish["id"] in used:
                continue
            selected.append(item)
            used.add(item.dish["id"])
            search(seat + 1, index + 1 if same_group else 0, subtotal + item.price,
                   rating + c.paise(item.dish["rating"]), waste + item.nutrition.serving_millis - 1000)
            used.remove(item.dish["id"])
            selected.pop()

    search(0, 0, 0, 0, 0)
    if best is not None:
        (rating, waste, total), items = best
        status = "FEASIBLE"
    elif cheapest is not None:
        (total, rating, waste), items = cheapest
        status = "BUDGET_INFEASIBLE"
    else:
        return {"status": "STRUCTURALLY_INFEASIBLE", "items": []}
    return {"status": status, "total_paise": total, "minimum_increase_paise": max(0, total - budget),
            "average_rating": -rating / (100 * len(seats)), "wasted_servings": waste / 1000,
            "items": [{**item.dish, "group": group, "servings": item.nutrition.serving_millis / 1000}
                      for group, item in zip(seats, items, strict=True)]}
