"""Explicit synthetic contract lot geometry; never an authenticated exchange specification."""
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .instruments import InstrumentError, InstrumentRules, _decimal


@dataclass(frozen=True, slots=True)
class SyntheticContract:
    """Fixture contract multiplier: base units per contract; market rules in contracts.

    This is deliberately not a parser of actual venue metadata. An unresolved
    venue book amount cannot be converted by supplying this object.
    """

    symbol: str
    multiplier: Decimal
    rules: InstrumentRules

    def __post_init__(self):
        if type(self.symbol) is not str or not self.symbol.endswith("USDT"):
            raise InstrumentError("synthetic linear quote symbol required")
        if type(self.multiplier) is not Decimal or type(self.rules) is not InstrumentRules:
            raise InstrumentError("explicit fixture multiplier and static lot/market rules required")
        object.__setattr__(self, "multiplier", _decimal(self.multiplier))

    def to_dict(self):
        return {"source": "synthetic-only", "symbol": self.symbol,
                "multiplier_base_per_contract": format(self.multiplier, "f"),
                "market_rules_contract_units": self.rules.to_dict()}

    def quantity(self, budget_base, mark_price):
        """Floor contracts under available base amount; zero when static filters fail."""
        with localcontext() as ctx:
            ctx.prec = 96
            budget = Decimal(str(budget_base))
            mark = Decimal(str(mark_price))
            r = self.rules
            cap = min(budget / self.multiplier, r.market_max_qty)
            if cap < r.market_min_qty:
                return 0.0
            contracts = (cap - (cap - r.market_min_qty) % r.market_step_size).quantize(
                Decimal(1).scaleb(min(r.market_min_qty.as_tuple().exponent,
                                     r.market_step_size.as_tuple().exponent)))
            try:
                # Static minimum notional is in quote units; the mark price
                # per contract is base mark times base units per contract.
                r.check_market(contracts, mark * self.multiplier)
            except InstrumentError:
                return 0.0
            return float(contracts * self.multiplier)
