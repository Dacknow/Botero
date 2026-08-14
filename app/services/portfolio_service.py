# app/services/portfolio_service.py
# ─────────────────────────────────────────────────────────
# PortfolioService — CRUD de portafolios y posiciones.
# HERENCIA: BaseService → PortfolioService
# ─────────────────────────────────────────────────────────
from datetime import date
from app.services.base_service import BaseService
from app.models.portfolio import Portfolio, Position, EquityHistory
from app import db


class PortfolioService(BaseService):

    service_name = "portfolio_service"

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "create" and not kwargs.get("name"):
            raise ValueError("name es requerido")
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action")
        dispatch = {
            "create":          self._create,
            "get":             self._get,
            "list":            self._list,
            "delete":          self._delete,
            "add_position":    self._add_position,
            "update_position": self._update_position,
            "remove_position": self._remove_position,
            "record_equity":   self._record_equity,
            "equity_history":  self._equity_history,
        }
        handler = dispatch.get(action)
        if not handler:
            raise ValueError(f"Acción desconocida: {action}")
        return handler(**kwargs)

    def _create(self, **kwargs):
        pf = Portfolio.create(
            user_id      = kwargs["user_id"],
            name         = kwargs["name"],
            initial_cash = float(kwargs.get("initial_cash", 1000)),
            cash         = float(kwargs.get("initial_cash", 1000)),
            mode         = kwargs.get("mode", "paper"),
        )
        self.emit_event("portfolio_created", {
            "portfolio_id": pf.id, "name": pf.name
        })
        return pf.to_dict()

    def _get(self, **kwargs):
        pf = Portfolio.find_by_id(kwargs["portfolio_id"])
        if not pf:
            raise ValueError("Portafolio no encontrado")
        result = pf.to_dict()
        result["positions"] = [p.to_dict() for p in pf.positions]
        return result

    def _list(self, **kwargs):
        user_id = kwargs.get("user_id")
        query   = Portfolio.query
        if user_id:
            query = query.filter_by(user_id=user_id)
        return [pf.to_dict() for pf in query.all()]

    def _delete(self, **kwargs):
        Portfolio.delete(kwargs["portfolio_id"])
        self.emit_event("portfolio_deleted", {"portfolio_id": kwargs["portfolio_id"]})
        return {"deleted": True}

    def _add_position(self, **kwargs):
        """Agrega o actualiza una posición en el portafolio."""
        pf = Portfolio.find_by_id(kwargs["portfolio_id"])
        if not pf:
            raise ValueError("Portafolio no encontrado")

        # Buscar posición existente del mismo símbolo
        existing = next(
            (p for p in pf.positions if p.symbol == kwargs["symbol"]),
            None
        )

        if existing:
            # Actualizar posición existente (promedio ponderado)
            total_units = existing.units + kwargs["units"]
            existing.avg_price = (
                (existing.units * existing.avg_price +
                 kwargs["units"] * kwargs["price"]) / total_units
            )
            existing.units = total_units
        else:
            pos = Position(
                portfolio_id = kwargs["portfolio_id"],
                symbol       = kwargs["symbol"],
                units        = kwargs["units"],
                avg_price    = kwargs["price"],
            )
            db.session.add(pos)

        # Descontar cash
        pf.cash -= kwargs["units"] * kwargs["price"]
        db.session.commit()

        self.emit_event("position_opened", {
            "portfolio_id": pf.id,
            "symbol":       kwargs["symbol"],
            "units":        kwargs["units"],
        })
        return pf.to_dict()

    def _update_position(self, **kwargs):
        pos = Position.find_by_id(kwargs["position_id"])
        if not pos:
            raise ValueError("Posición no encontrada")
        pos.units     = kwargs.get("units", pos.units)
        pos.avg_price = kwargs.get("price", pos.avg_price)
        db.session.commit()
        self.emit_event("position_updated", {
            "position_id": pos.id,
            "portfolio_id": pos.portfolio_id,
            "symbol": pos.symbol,
        })
        return pos.to_dict()

    def _remove_position(self, **kwargs):
        pos = Position.find_by_id(kwargs["position_id"])
        if not pos:
            raise ValueError("Posición no encontrada")
        # Recuperar cash
        pf = pos.portfolio
        pf.cash += pos.units * pos.avg_price
        db.session.delete(pos)
        db.session.commit()
        self.emit_event("position_closed", {
            "position_id": kwargs["position_id"],
            "portfolio_id": pf.id,
            "symbol": pos.symbol,
        })
        return {"removed": True}

    def _record_equity(self, **kwargs):
        """Registra el equity diario del portafolio."""
        pf = Portfolio.find_by_id(kwargs["portfolio_id"])
        if not pf:
            raise ValueError("Portafolio no encontrado")

        today   = date.today()
        pnl_pct = (pf.total_equity / pf.initial_cash - 1) if pf.initial_cash else 0

        # Upsert — actualiza si ya existe el registro de hoy
        existing = EquityHistory.query.filter_by(
            portfolio_id=pf.id, date=today
        ).first()

        if existing:
            existing.equity  = pf.total_equity
            existing.cash    = pf.cash
            existing.pnl_pct = pnl_pct
        else:
            db.session.add(EquityHistory(
                portfolio_id = pf.id,
                date         = today,
                equity       = pf.total_equity,
                cash         = pf.cash,
                pnl_pct      = pnl_pct,
            ))
        db.session.commit()
        return {"equity": pf.total_equity, "pnl_pct": pnl_pct}

    def _equity_history(self, **kwargs):
        pf = Portfolio.find_by_id(kwargs["portfolio_id"])
        if not pf:
            raise ValueError("Portafolio no encontrado")
        return [e.to_dict() for e in
                sorted(pf.equity_history, key=lambda e: e.date)]