# app/services/regime_service.py
from app.services.base_service import BaseService


class RegimeService(BaseService):

    service_name = "regime_service"

    def validate(self, **kwargs) -> bool:
        if "btc_prices" not in kwargs:
            raise ValueError("Se requiere 'btc_prices'")
        return True

    def execute(self, **kwargs):
        prices = kwargs["btc_prices"]
        ma     = sum(prices[-20:]) / 20  # MA simple 20 días
        last   = prices[-1]

        if last > ma * 1.05:
            regime = "bull"
        elif last < ma * 0.95:
            regime = "bear"
        else:
            regime = "sideways"

        self.emit_event("regime_changed", {"regime": regime})
        return {"regime": regime, "ma20": ma, "last_price": last}