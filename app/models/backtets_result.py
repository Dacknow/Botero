# app/models/backtest_result.py
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class BacktestResult(db.Model, CRUDMixin):
    __tablename__ = "backtest_results"

    id          = db.Column(db.Integer, primary_key=True)
    strategy_id = db.Column(db.Integer, db.ForeignKey("strategies.id"), nullable=False)
    # Métricas principales
    cagr        = db.Column(db.Float)
    sharpe      = db.Column(db.Float)
    sortino     = db.Column(db.Float)
    max_dd      = db.Column(db.Float)
    calmar      = db.Column(db.Float)
    total_return = db.Column(db.Float)
    n_days      = db.Column(db.Integer)
    # Walk-forward
    wf_avg_cagr   = db.Column(db.Float)
    wf_avg_sharpe = db.Column(db.Float)
    wf_avg_max_dd = db.Column(db.Float)
    wf_positive_pct = db.Column(db.Float)
    # Metadata
    run_by      = db.Column(db.Integer, db.ForeignKey("users.id"))
    run_at      = db.Column(db.DateTime, default=datetime.utcnow)

    strategy    = db.relationship("Strategy", back_populates="backtest_results")

    def to_dict(self):
        return {
            "id":              self.id,
            "strategy_id":     self.strategy_id,
            "cagr":            self.cagr,
            "sharpe":          self.sharpe,
            "sortino":         self.sortino,
            "max_dd":          self.max_dd,
            "calmar":          self.calmar,
            "total_return":    self.total_return,
            "n_days":          self.n_days,
            "wf_avg_cagr":     self.wf_avg_cagr,
            "wf_avg_sharpe":   self.wf_avg_sharpe,
            "wf_avg_max_dd":   self.wf_avg_max_dd,
            "wf_positive_pct": self.wf_positive_pct,
            "run_at":          str(self.run_at),
        }