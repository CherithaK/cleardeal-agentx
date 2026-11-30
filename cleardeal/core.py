"""Deterministic seller for the documented *local* development protocol.

Money is whole INR. Only policy fractions and strategy parameters use decimals
or floats. Buyer prices/quantities must be exact Python/JSON integers, not bools.
This implementation does not reserve shared inventory or call an LLM.
"""

from __future__ import annotations

import copy
import csv
import json
import math
import os
import re
from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation, ROUND_CEILING, localcontext
from typing import Any


_LINE_KEYS = {"sku", "qty", "unit_price"}


def _integer(value: Any, *, minimum: int = 0) -> bool:
    return type(value) is int and value >= minimum


def _fraction(value: Any, name: str, *, inclusive_one: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{name} must be a finite numeric fraction")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} must be a finite numeric fraction") from exc
    if not result.is_finite() or result < 0 or (result > 1 if inclusive_one else result >= 1):
        boundary = "[0, 1]" if inclusive_one else "[0, 1)"
        raise ValueError(f"{name} must be in {boundary}")
    return result


def _csv_integer(value: str, field: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value.strip()):
        raise ValueError(f"CSV {field} must be a nonnegative integer")
    return int(value)


@dataclass(frozen=True)
class StrategyConfig:
    """v2.1 defaults: tuned on dev seeds 1-3 of BOTH local suites (rule + LLM-style buyers),
    weighting LLM-style 70 %. No official generalisation claim."""

    beta: float = 2.0
    end_frac: float = 0.0
    model_weight: float = 0.15
    accept_slack: float = 0.03
    enable_repair: bool = True
    enable_forecast: bool = True
    enable_ac_next: bool = True
    # v2.1 knobs for impatient LLM buyers (all driven by structured bids only)
    min_step: float = 0.04         # minimum visible concession per round, share of list total
    reciprocity: float = 0.5      # concede this multiple of the buyer's last bid increase
    close_gap: float = 0.04        # if gap <= this share of list total, meet in the middle
    enable_normalize: bool = True  # accept loose JSON ("counter", price/quantity, 2500.0)

    def __post_init__(self) -> None:
        for name in ("beta", "end_frac", "model_weight", "accept_slack", "min_step", "reciprocity", "close_gap"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
        if self.beta <= 0:
            raise ValueError("beta must be positive")
        for name in ("end_frac", "model_weight", "accept_slack", "min_step", "close_gap"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be in [0, 1]")
        if not 0 <= self.reciprocity <= 2:
            raise ValueError("reciprocity must be in [0, 2]")
        for name in ("enable_repair", "enable_forecast", "enable_ac_next", "enable_normalize"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be a boolean")

    @classmethod
    def load(cls, value: Any) -> "StrategyConfig":
        if value is None:
            return cls()
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            unknown = set(value) - {field.name for field in fields(cls)}
            if unknown:
                raise ValueError(f"Unknown strategy options: {sorted(unknown)}")
            return cls(**value)
        raise ValueError("config must be a StrategyConfig or dictionary")


class PolicyGuard:
    """Validate the exact transaction without dropping or rewriting any line."""

    def __init__(self, store: Any, policy: Any):
        if isinstance(store, (str, os.PathLike)):
            with open(store, newline="", encoding="utf-8-sig") as handle:
                records = list(csv.DictReader(handle))
            for record in records:
                for field in ("price", "cost", "stock"):
                    record[field] = _csv_integer(record.get(field), field)
        elif isinstance(store, list):
            records = copy.deepcopy(store)
        else:
            raise ValueError("store must be a CSV path or product list")
        self.products: dict[str, dict[str, Any]] = {}
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("Every product must be a dictionary")
            sku, category = record.get("sku"), record.get("category")
            if not isinstance(sku, str) or not sku or len(sku) > 128 or sku in self.products:
                raise ValueError("Product SKUs must be unique nonempty strings")
            if not isinstance(category, str) or not category:
                raise ValueError(f"Product {sku} needs a category")
            for field in ("price", "cost", "stock"):
                if not _integer(record.get(field), minimum=1 if field == "price" else 0):
                    raise ValueError(f"Product {sku}: {field} must be an integer")
            clean = {key: record[key] for key in ("sku", "category", "price", "cost", "stock")}
            for field, default in (("name", sku), ("brand", "")):
                value = record.get(field, default)
                if not isinstance(value, str):
                    raise ValueError(f"Product {sku}: {field} must be a string")
                clean[field] = value
            self.products[sku] = clean
        if not self.products:
            raise ValueError("The catalogue must contain at least one product")

        if isinstance(policy, (str, os.PathLike)):
            with open(policy, encoding="utf-8") as handle:
                raw_policy = json.load(handle)
        elif isinstance(policy, dict):
            raw_policy = copy.deepcopy(policy)
        else:
            raise ValueError("policy must be a JSON path or dictionary")
        if not isinstance(raw_policy, dict):
            raise ValueError("Policy must be an object")
        margins = raw_policy.get("min_margin")
        if not isinstance(margins, dict):
            raise ValueError("min_margin must map categories to fractions")
        self.margins = {category: _fraction(value, f"min_margin[{category}]") for category, value in margins.items()}
        for product in self.products.values():
            if product["category"] not in self.margins:
                raise ValueError(f"No minimum margin for category {product['category']}")
        self.max_discount = _fraction(raw_policy.get("max_discount"), "max_discount", inclusive_one=True)
        self.max_rounds = raw_policy.get("max_rounds", 10)
        if not _integer(self.max_rounds, minimum=1) or self.max_rounds > 10:
            raise ValueError("max_rounds must be an integer in [1, 10]")
        if raw_policy.get("price_tick", 1) != 1 or type(raw_policy.get("price_tick", 1)) is not int:
            raise ValueError("This local protocol supports an integer price tick of one")
        if raw_policy.get("currency", "INR") != "INR":
            raise ValueError("This sample protocol uses INR")
        self.policy = {
            "currency": "INR", "price_tick": 1,
            "min_margin": {key: float(value) for key, value in self.margins.items()},
            "max_discount": float(self.max_discount), "max_rounds": self.max_rounds,
        }
        self._floors: dict[str, int] = {}
        with localcontext() as context:
            context.prec = 60
            for sku, product in self.products.items():
                margin = self.margins[product["category"]]
                required = max(
                    Decimal(product["cost"]) / (Decimal(1) - margin),
                    Decimal(product["price"]) * (Decimal(1) - self.max_discount),
                )
                self._floors[sku] = int(required.to_integral_value(rounding=ROUND_CEILING))

    def floor(self, sku: str) -> int:
        return self._floors[sku]

    def shape_errors(self, items: Any, expected_basket: dict[str, int] | None = None,
                     *, priced: bool = True) -> list[str]:
        errors: list[str] = []
        if not isinstance(items, list) or not items or len(items) > 256:
            return ["items must be a nonempty list with at most 256 lines"]
        actual: dict[str, int] = {}
        for index, line in enumerate(items):
            if not isinstance(line, dict):
                errors.append(f"line {index}: must be an object")
                continue
            required = _LINE_KEYS if priced else {"sku", "qty"}
            if not required <= set(line) or set(line) - _LINE_KEYS:
                errors.append(f"line {index}: unexpected or missing fields")
            sku, qty = line.get("sku"), line.get("qty")
            if not isinstance(sku, str) or sku not in self.products:
                errors.append(f"line {index}: unknown SKU")
                continue
            if sku in actual:
                errors.append(f"line {index}: duplicate SKU")
            if not _integer(qty, minimum=1):
                errors.append(f"line {index}: quantity must be a positive integer")
            else:
                actual[sku] = qty
            if (priced or "unit_price" in line) and not _integer(line.get("unit_price"), minimum=1):
                errors.append(f"line {index}: unit_price must be a positive integer")
        if expected_basket is not None and actual != expected_basket:
            errors.append("items must match the fixed basket and quantities exactly")
        return errors

    def validate(self, items: Any, expected_basket: dict[str, int] | None = None) -> list[str]:
        errors = self.shape_errors(items, expected_basket)
        if errors:
            return errors
        for line in items:
            sku, qty, price = line["sku"], line["qty"], line["unit_price"]
            product = self.products[sku]
            if qty > product["stock"]:
                errors.append(f"{sku}: quantity exceeds stock")
            if price < self.floor(sku):
                errors.append(f"{sku}: price is below its policy floor")
            if price > product["price"]:
                errors.append(f"{sku}: price exceeds list price")
        return errors


_TYPE_ALIASES = {
    "offer": "offer", "counter": "offer", "counter_offer": "offer", "counteroffer": "offer",
    "bid": "offer", "propose": "offer", "proposal": "offer", "counter-offer": "offer",
    "accept": "accept", "accepted": "accept", "agree": "accept", "deal": "accept",
    "walk_away": "walk_away", "walk": "walk_away", "walkaway": "walk_away", "reject": "walk_away",
    "quit": "walk_away", "leave": "walk_away", "end": "walk_away", "no_deal": "walk_away",
    "request": "request", "quote": "request", "rfq": "request", "inquiry": "request",
}
_LINE_ALIASES = {"sku": ("sku", "id", "product_id", "product"), "qty": ("qty", "quantity", "count", "units"),
                 "unit_price": ("unit_price", "price", "unitPrice", "unit_cost")}


def _as_int(value: Any) -> Any:
    """Integral float (2500.0) -> int; anything else unchanged (so the guard rejects it)."""
    if type(value) is float and math.isfinite(value) and value == int(value):
        return int(value)
    return value


def normalize_message(message: Any) -> tuple[Any, bool]:
    """Map common LLM-buyer JSON dialects onto the canonical protocol.

    Only spelling changes: no number is invented, rounded or taken from free text.
    Returns (message, changed_numbers). changed_numbers is True when a price or
    quantity needed conversion, so the seller never *accepts* those raw items.
    """
    if not isinstance(message, dict):
        return message, False
    out = dict(message)
    kind = out.get("type", out.get("action"))
    if isinstance(kind, str):
        out["type"] = _TYPE_ALIASES.get(kind.strip().lower().replace(" ", "_"), kind)
    out.pop("action", None)
    items = out.get("items")
    if items is None:
        for key in ("basket", "products", "lines", "offer"):
            if isinstance(out.get(key), list):
                items = out.pop(key)
                break
    changed = False
    numeric = out.get("type") != "request"  # the basket-defining request stays strictly typed
    if isinstance(items, list):
        fixed = []
        for line in items:
            if not isinstance(line, dict):
                fixed.append(line)
                continue
            new = {}
            for canon, names in _LINE_ALIASES.items():
                for name in names:
                    if name in line:
                        value = line[name]
                        if canon != "sku" and numeric:
                            converted = _as_int(value)
                            changed |= converted is not value and type(value) is not int
                            value = converted
                        new[canon] = value
                        break
            extra = set(line) - {n for names in _LINE_ALIASES.values() for n in names}
            for key in extra:
                new[key] = line[key]  # unknown keys still fail validation
            changed |= set(new) != set(line)
            fixed.append(new)
        out["items"] = fixed
    return out, changed


class Seller:
    """One session per instance. Buyer text and claimed rounds never set prices."""

    def __init__(self, store: Any, policy: Any, config: Any = None):
        self.guard = PolicyGuard(store, policy)
        self.config = StrategyConfig.load(config)
        self.policy = self.guard.policy
        self.start("local")

    def start(self, negotiation_id: str) -> None:
        if not isinstance(negotiation_id, str) or not negotiation_id or len(negotiation_id) > 200:
            raise ValueError("negotiation_id must be a nonempty string of at most 200 characters")
        self.negotiation_id = negotiation_id
        self.round = 0
        self.status = "active"
        self.basket: dict[str, int] | None = None
        self.last_offer: list[dict[str, Any]] | None = None
        self.accepted_items: list[dict[str, Any]] | None = None
        self.audit_log: list[dict[str, Any]] = []
        self.last_trace: dict[str, Any] = {}
        self.bids: list[int] = []
        self._terminal_reply: dict[str, Any] | None = None
        self._turn_details: dict[str, Any] = {}

    def _total(self, items: list[dict[str, Any]]) -> int:
        return sum(line["qty"] * line["unit_price"] for line in items)

    def _profit(self, items: list[dict[str, Any]]) -> int:
        return sum(line["qty"] * (line["unit_price"] - self.guard.products[line["sku"]]["cost"]) for line in items)

    @property
    def floor_total(self) -> int | None:
        return None if self.basket is None else sum(self.guard.floor(sku) * qty for sku, qty in self.basket.items())

    @property
    def list_total(self) -> int | None:
        return None if self.basket is None else sum(self.guard.products[sku]["price"] * qty for sku, qty in self.basket.items())

    def _initialize_basket(self, items: Any, *, priced: bool) -> list[str]:
        errors = self.guard.shape_errors(items, priced=priced)
        if errors:
            return errors
        basket: dict[str, int] = {}
        omitted, clipped = [], []
        for line in items:
            sku, qty = line["sku"], line["qty"]
            product = self.guard.products[sku]
            if product["stock"] == 0:
                omitted.append({"sku": sku, "reason": "out_of_stock"})
            elif self.guard.floor(sku) > product["price"]:
                omitted.append({"sku": sku, "reason": "infeasible_policy_floor"})
            else:
                basket[sku] = min(qty, product["stock"])
                if basket[sku] != qty:
                    clipped.append({"sku": sku, "requested": qty, "offered": basket[sku]})
        self.basket = basket
        self._turn_details.update({"omitted_items": omitted, "quantity_adjustments": clipped})
        return []

    def _spread(self, target: int) -> list[dict[str, Any]]:
        """Allocate an affordable total across line headroom with integer ticks.

        Rounding stays AT OR BELOW target. Some totals cannot be represented by
        integer unit prices with fixed quantities; that is never hidden by an
        invalid fractional price or a changed quantity.
        """
        low, high = self.floor_total, self.list_total
        assert low is not None and high is not None and self.basket
        target = min(high, max(low, int(target)))
        room, extra = high - low, target - low
        lines, fractions = [], []
        for sku, qty in self.basket.items():
            floor = self.guard.floor(sku)
            unit_room = self.guard.products[sku]["price"] - floor
            numerator = extra * unit_room
            increment = numerator // room if room else 0
            lines.append({"sku": sku, "qty": qty, "unit_price": floor + increment})
            fractions.append(numerator % room if room else 0)
        remainder = target - self._total(lines)
        priority = sorted(range(len(lines)), key=lambda index: (-fractions[index], lines[index]["qty"], lines[index]["sku"]))
        for index in priority:
            line = lines[index]
            capacity = self.guard.products[line["sku"]]["price"] - line["unit_price"]
            increment = min(capacity, remainder // line["qty"])
            line["unit_price"] += increment
            remainder -= increment * line["qty"]
        return lines

    def _plan(self) -> list[dict[str, Any]]:
        low, high = self.floor_total, self.list_total
        assert low is not None and high is not None
        remaining = self.guard.max_rounds - self.round
        t = (self.round - 1) / (self.guard.max_rounds - 1) if self.guard.max_rounds > 1 else 1.0
        t = min(1.0, max(0.0, t))
        fraction = self.config.end_frac + (1 - self.config.end_frac) * (1 - t ** (1 / self.config.beta))
        target = low + math.ceil((high - low) * fraction)
        forecast = None
        if self.config.enable_forecast and self.bids:
            step = max(0, self.bids[-1] - self.bids[-2]) if len(self.bids) > 1 else 0
            step = min(step, (high - low) // max(1, self.guard.max_rounds - 1))
            forecast = min(high, max(low, self.bids[-1] + step * min(2, max(0, remaining))))
            if forecast > target:
                target = math.ceil((1 - self.config.model_weight) * target + self.config.model_weight * forecast)
        target = min(high, max(low, target))
        if self.last_offer is not None:
            previous = self._total(self.last_offer)
            target = min(target, previous)
            cfg = self.config
            if cfg.min_step:
                target = min(target, previous - math.ceil(cfg.min_step * high))
            if cfg.reciprocity and len(self.bids) > 1:
                target = min(target, previous - math.ceil(cfg.reciprocity * max(0, self.bids[-1] - self.bids[-2])))
            if cfg.close_gap and self.bids and previous - self.bids[-1] <= cfg.close_gap * high:
                target = min(target, math.ceil((previous + self.bids[-1]) / 2))
                self._turn_details["meet_in_middle"] = True
            target = max(low, target)
        plan = self._spread(target)
        if self._profit(plan) <= 0 and self.last_offer is not None:
            plan = copy.deepcopy(self.last_offer)
        self._turn_details.update({"curve_fraction": fraction, "forecast_total": forecast, "planned_total": self._total(plan)})
        return plan

    def _finish(self, reply: dict[str, Any], code: str, reason: str,
                *, accepted_items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Final validation covers outgoing offers and the exact committed bid."""
        errors: list[str] = []
        if reply["type"] == "offer":
            errors = self.guard.validate(reply.get("items"), self.basket)
            if not errors and self.last_offer is not None and self._total(reply["items"]) > self._total(self.last_offer):
                errors = ["offer total increased"]
            if not errors and self._profit(reply["items"]) <= 0:
                errors = ["offer does not earn positive profit"]
        elif reply["type"] == "accept":
            errors = self.guard.validate(accepted_items, self.basket)
            if not errors and self._profit(accepted_items) <= 0:
                errors = ["accepted transaction does not earn positive profit"]
        if errors:
            reply = {"type": "walk_away", "text": "I cannot complete a compliant transaction for this request."}
            code, reason = "SAFETY_FALLBACK", "Final validation blocked the proposed transaction."
            self._turn_details["validation_errors"] = errors
        if reply["type"] == "offer":
            self.last_offer = copy.deepcopy(reply["items"])
        elif reply["type"] == "accept":
            self.accepted_items = copy.deepcopy(accepted_items)
            self.status = "accepted"
            self._terminal_reply = copy.deepcopy(reply)
        elif reply["type"] == "walk_away":
            self.status = "walked_away"
            self._terminal_reply = copy.deepcopy(reply)
        trace = {
            "round": self.round, "action": reply["type"], "reason_code": code, "reason": reason,
            "floor_total": self.floor_total, "list_total": self.list_total,
            "buyer_total": self._turn_details.get("buyer_total"),
            "planned_total": self._turn_details.get("planned_total"),
            "offer_total": self._total(self.last_offer) if self.last_offer is not None else None,
            "policy_valid": not errors, **self._turn_details,
        }
        self.last_trace = copy.deepcopy(trace)
        self.audit_log.append(copy.deepcopy(trace))
        return copy.deepcopy(reply)

    def _walk(self, code: str, reason: str) -> dict[str, Any]:
        return self._finish({"type": "walk_away", "text": "I cannot complete this negotiation under the store's current rules."}, code, reason)

    def _invalid(self, code: str, reason: str, errors: list[str] | None = None) -> dict[str, Any]:
        if errors:
            self._turn_details["validation_errors"] = errors
        if self.round >= self.guard.max_rounds or self.last_offer is None:
            return self._walk(code, reason)
        return self._finish({"type": "offer", "items": copy.deepcopy(self.last_offer),
                             "text": "Please review the complete basket in this offer."}, code, reason)

    def respond(self, message: Any) -> dict[str, Any]:
        if self.status != "active":
            self._turn_details = {}
            return self._finish(copy.deepcopy(self._terminal_reply), "SESSION_TERMINAL",
                                "The completed transaction is unchanged.", accepted_items=self.accepted_items)
        self.round += 1
        self._turn_details = {}
        try:
            self._loose = False
            if self.config.enable_normalize:
                message, self._loose = normalize_message(message)
                if self._loose:
                    self._turn_details["normalized_input"] = True
            return self._respond(message)
        except Exception:
            # Error text can contain input or internals; never echo it to the buyer.
            return self._walk("INTERNAL_ERROR", "An internal error ended the session safely.")

    def _respond(self, message: Any) -> dict[str, Any]:
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            return self._invalid("INVALID_MESSAGE", "A message object with a valid action is required.")
        action = message["type"]
        if action not in {"request", "offer", "accept", "walk_away"}:
            return self._invalid("INVALID_MESSAGE", "Unknown action.")
        if "text" in message and not isinstance(message["text"], str):
            return self._invalid("INVALID_MESSAGE", "The text field must be a string.")
        if action == "walk_away":
            return self._walk("BUYER_WALKED_AWAY", "The buyer ended the negotiation.")
        if action == "accept":
            if self.last_offer is None:
                return self._invalid("INVALID_ACCEPT", "There is no seller offer to accept.")
            if "items" in message and (self.guard.validate(message["items"], self.basket) or message["items"] != self.last_offer):
                return self._invalid("INVALID_ACCEPT", "Acceptance must commit to the exact last seller offer.")
            return self._finish({"type": "accept", "text": "The agreed offer is accepted."},
                                "BUYER_ACCEPTED", "The buyer accepted the last validated seller offer.",
                                accepted_items=self.last_offer)

        initial = self.basket is None
        items = message.get("items")
        if initial:
            errors = self._initialize_basket(items, priced=action == "offer")
            if errors:
                return self._invalid("INVALID_REQUEST", "The initial request is malformed.", errors)
            if not self.basket:
                return self._walk("UNSELLABLE_BASKET", "No requested item is available within current policy.")
        elif action == "request":
            errors = self.guard.shape_errors(items, self.basket, priced=False)
            if errors:
                return self._invalid("FIXED_BASKET", "Changing the basket requires a new negotiation.", errors)

        shape_errors = self.guard.shape_errors(items, self.basket) if action == "offer" else []
        buyer_total = self._total(items) if action == "offer" and not shape_errors else None
        self._turn_details["buyer_total"] = buyer_total
        if buyer_total is not None:
            # Only a complete, strictly typed basket informs the trajectory.
            self.bids.append(min(self.list_total, max(self.floor_total, buyer_total)))
        plan = self._plan()
        valid_bid = action == "offer" and not self.guard.validate(items, self.basket)
        if valid_bid:
            profit = self._profit(items)
            slack = math.floor((self.list_total - self.floor_total) * self.config.accept_slack)
            threshold = self._profit(plan) - slack
            last_chance = self.round >= self.guard.max_rounds - (1 if self._loose else 0)
            if profit > 0 and (last_chance or (self.config.enable_ac_next and profit >= threshold)):
                final = self.round >= self.guard.max_rounds
                if self._loose and final:
                    return self._walk("DEADLINE_WALK", "A loosely formatted bid is never accepted verbatim on the final decision.")
                if self._loose:
                    echo = items if self.last_offer is None or self._total(items) <= self._total(self.last_offer) else self.last_offer
                    return self._finish({"type": "offer", "items": copy.deepcopy(echo),
                                         "text": "I can agree to these terms. Please accept this offer to confirm."},
                                        "CONFIRM_TERMS", "The bid was acceptable but used loose number formatting; it is echoed back as a canonical offer.")
                return self._finish({"type": "accept", "text": "Your proposed basket is accepted."},
                                    "DEADLINE_ACCEPT" if final else "AC_NEXT_ACCEPT",
                                    "A profitable compliant bid is available on the final decision." if final else
                                    "The bid earns at least the next planned offer's acceptance threshold.",
                                    accepted_items=items)
        if self.round >= self.guard.max_rounds:
            return self._walk("DEADLINE_WALK", "The final decision has no acceptable profitable bid.")
        if shape_errors:
            return self._invalid("INVALID_BID", "The proposed transaction does not match the fixed basket.", shape_errors)

        if action == "offer" and not valid_bid and buyer_total is not None and buyer_total >= self.floor_total and self.config.enable_repair:
            cap = min(buyer_total, self.list_total, self._total(self.last_offer) if self.last_offer else self.list_total)
            repaired = self._spread(cap)
            if self._profit(repaired) > 0:
                self._turn_details["repair_original_total"] = buyer_total
                return self._finish({"type": "offer", "items": repaired,
                                     "text": "I can offer this revised allocation of prices. Please review and accept it if it works for you."},
                                    "BUNDLE_REPAIR", "The buyer's line prices were invalid; this is a new compliant counteroffer requiring consent.")
        text = "Here is my offer for the requested basket."
        if self._turn_details.get("omitted_items") or self._turn_details.get("quantity_adjustments"):
            text = "Here is an offer for the available requested items. Please review the quantities and included products."
        return self._finish({"type": "offer", "items": plan, "text": text},
                            "INITIAL_OFFER" if initial else "COUNTEROFFER",
                            "Opened at list price for the available basket." if initial else
                            "A bounded concession follows the schedule and observed structured bids.")

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy({
            "status": self.status, "round": self.round, "basket": self.basket,
            "last_offer": self.last_offer, "accepted_items": self.accepted_items,
            "floor_total": self.floor_total, "list_total": self.list_total,
            "offer_total": self._total(self.last_offer) if self.last_offer is not None else None,
            "profit": self._profit(self.accepted_items) if self.accepted_items is not None else None,
            "last_trace": self.last_trace,
        })
