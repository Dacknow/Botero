# app/models/backtest_result.py
# app/models/backtets_result.py
from datetime import datetime
from decimal import Decimal
from app import db
from app.models.base import CRUDMixin


class BacktestResult(db.Model, CRUDMixin):
    __tablename__ = "backtest_results"

    id              = db.Column(db.Integer, primary_key=True)
    strategy_id     = db.Column(db.Integer, db.ForeignKey("strategies.id"), nullable=False)
    # Métricas principales
    cagr            = db.Column(db.Numeric(10, 4))
    sharpe          = db.Column(db.Numeric(10, 4))
    sortino         = db.Column(db.Numeric(10, 4))
    max_dd          = db.Column(db.Numeric(10, 4))
    calmar          = db.Column(db.Numeric(10, 4))
    total_return    = db.Column(db.Numeric(12, 4))
    n_days          = db.Column(db.Integer)
    # Walk-forward
    wf_avg_cagr     = db.Column(db.Numeric(10, 4))
    wf_avg_sharpe   = db.Column(db.Numeric(10, 4))
    wf_avg_max_dd   = db.Column(db.Numeric(10, 4))
    wf_positive_pct = db.Column(db.Numeric(6, 2))
    # Metadata
    run_by          = db.Column(db.Integer, db.ForeignKey("users.id"))
    run_at          = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    strategy        = db.relationship("Strategy", back_populates="backtest_results")

    @staticmethod
    def _to_float(val):
        return float(val) if val is not None else None

    def to_dict(self):
        return {
            "id":              self.id,
            "strategy_id":     self.strategy_id,
            "cagr":            self._to_float(self.cagr),
            "sharpe":          self._to_float(self.sharpe),
            "sortino":         self._to_float(self.sortino),
            "max_dd":          self._to_float(self.max_dd),
            "calmar":          self._to_float(self.calmar),
            "total_return":    self._to_float(self.total_return),
            "n_days":          self.n_days,
            "wf_avg_cagr":     self._to_float(self.wf_avg_cagr),
            "wf_avg_sharpe":   self._to_float(self.wf_avg_sharpe),
            "wf_avg_max_dd":   self._to_float(self.wf_avg_max_dd),
            "wf_positive_pct": self._to_float(self.wf_positive_pct),
            "run_at":          str(self.run_at),
        }