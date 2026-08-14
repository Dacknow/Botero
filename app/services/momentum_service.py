# app/services/momentum_service.py
# ─────────────────────────────────────────────────────────
# Otro hijo de BaseService — mismo contrato, lógica distinta.
# Demuestra que el polimorfismo permite tratar todos los
# servicios de forma uniforme desde el controller.
# ─────────────────────────────────────────────────────────
from app.services.base_service import BaseService


class MomentumService(BaseService):

    service_name = "momentum_service"

    def validate(self, **kwargs) -> bool:
        """Valida que lleguen los precios necesarios."""
        if "prices" not in kwargs:
            raise ValueError("Se requiere 'prices' para calcular momentum")
        return True

    def execute(self, **kwargs):
        """
        Calcula momentum simplificado y emite señal.
        En producción aquí va la lógica de Botero real.
        """
        prices  = kwargs["prices"]
        # Retorno de los últimos 30 días (simplificado)
        returns = {
            sym: (prices[sym][-1] - prices[sym][0]) / prices[sym][0]
            for sym in prices
        }
        # Top 3 por retorno
        top3 = sorted(returns, key=returns.get, reverse=True)[:3]

        signal = {"top_assets": top3, "returns": returns}

        # Evento que otros servicios pueden escuchar
        self.emit_event("signal_generated", signal)
        return signal