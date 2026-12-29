"""ShiftSmart KPI dashboard: weekly and cumulative gains over many breakdowns.

The data is read live from the replanning runs (shiftsmart.run) through a SQL view,
so every new run appears in the dashboard as soon as it is created.
"""
import copy
import random
from datetime import timedelta

from odoo import api, fields, models, tools

from . import engine
from .integration import PENALTIES, PARAMS


class ShiftSmartKpi(models.Model):
    _name = "shiftsmart.kpi"
    _description = "ShiftSmart weekly KPI"
    _auto = False
    _order = "week_start desc"

    week_start = fields.Date(string="Week", readonly=True)
    runs = fields.Integer(string="Breakdowns replanned", readonly=True)
    late_avoided = fields.Integer(string="Late orders avoided", readonly=True)
    tardiness_saved = fields.Float(string="Tardiness saved (h)", readonly=True)
    cost_saved = fields.Float(string="Cost saved", readonly=True)
    moved = fields.Integer(string="Orders moved", readonly=True)
    avg_compute_ms = fields.Float(string="Avg computing time (ms)", readonly=True)
    runs_cum = fields.Integer(string="Breakdowns (cumulative)", readonly=True)
    late_avoided_cum = fields.Integer(string="Late orders avoided (cumulative)", readonly=True)
    tardiness_saved_cum = fields.Float(string="Tardiness saved (h, cumulative)", readonly=True)
    cost_saved_cum = fields.Float(string="Cost saved (cumulative)", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW shiftsmart_kpi AS (
                SELECT
                    row_number() OVER (ORDER BY w.week_start) AS id,
                    w.week_start,
                    w.runs,
                    w.late_avoided,
                    w.tardiness_saved,
                    w.cost_saved,
                    w.moved,
                    w.avg_compute_ms,
                    SUM(w.runs) OVER cum AS runs_cum,
                    SUM(w.late_avoided) OVER cum AS late_avoided_cum,
                    SUM(w.tardiness_saved) OVER cum AS tardiness_saved_cum,
                    SUM(w.cost_saved) OVER cum AS cost_saved_cum
                FROM (
                    SELECT
                        date_trunc('week', run_date)::date AS week_start,
                        COUNT(*) AS runs,
                        SUM(late_before - late_after) AS late_avoided,
                        SUM(tardiness_before - tardiness_after) AS tardiness_saved,
                        SUM(cost_before - cost_after) AS cost_saved,
                        SUM(moved_count) AS moved,
                        AVG(compute_ms) AS avg_compute_ms
                    FROM shiftsmart_run
                    GROUP BY 1
                ) w
                WINDOW cum AS (ORDER BY w.week_start)
            )
        """)


class ShiftSmartRunDemo(models.Model):
    _inherit = "shiftsmart.run"

    is_demo = fields.Boolean(string="Demo data", default=False)

    @api.model
    def generate_demo(self, weeks=8, per_week=3, seed=2026):
        """Create simulated breakdowns spread over the last weeks.

        The scenarios are synthetic (random orders on 3 machines), but the plans are
        computed by the real ShiftSmart engine. They are flagged as demo data so that
        they can be filtered out or deleted, and must be labelled as such in a report.
        """
        rng = random.Random(seed)
        now = fields.Datetime.now()
        created = self.browse()
        for w in range(weeks, 0, -1):
            for n in range(per_week):
                machines = [1, 2, 3]
                broken = 1
                breakdown = rng.choice([2.0, 3.0, 4.0, 5.0])
                ops = []
                for i in range(rng.randint(6, 10)):
                    duration = rng.choice([1.0, 1.0, 2.0, 2.0, 3.0])
                    ops.append(engine.Op(
                        id=i, duration=duration,
                        due=rng.uniform(2.0, 14.0),
                        priority=rng.choices([0, 1, 2], weights=[6, 2, 2])[0],
                        machine=machines[i % 3], eligible=machines,
                        orig_start=float(i),
                    ))
                free_at = {m: 0.0 for m in machines}
                before = engine.replan(copy.deepcopy(ops), free_at, broken, breakdown,
                                       method="rightshift")
                after = engine.replan(copy.deepcopy(ops), free_at, broken, breakdown,
                                      method="shiftsmart", **PARAMS)
                run_date = now - timedelta(weeks=w - 1, days=rng.randint(0, 4),
                                           hours=rng.randint(0, 8))
                created |= self.create({
                    "name": "[DEMO] Simulated breakdown %d.%d" % (weeks - w + 1, n + 1),
                    "run_date": run_date,
                    "breakdown_hours": breakdown,
                    "orders_count": len(ops),
                    "moved_count": sum(1 for a, b in zip(after, before)
                                       if a.machine != b.machine or abs(a.start - b.start) > 1e-9),
                    "late_before": engine.late_count(before),
                    "late_after": engine.late_count(after),
                    "tardiness_before": engine.tardiness(before),
                    "tardiness_after": engine.tardiness(after),
                    "cost_before": engine.cost(before, PENALTIES),
                    "cost_after": engine.cost(after, PENALTIES),
                    "compute_ms": 0.1,
                    "is_demo": True,
                })
        self.env["shiftsmart.kpi"].flush_model()
        return created

    @api.model
    def action_generate_demo(self):
        self.generate_demo()
        return self.env["ir.actions.act_window"]._for_xml_id(
            "shiftsmart_results.action_shiftsmart_kpi")

    @api.model
    def action_delete_demo(self):
        self.search([("is_demo", "=", True)]).unlink()
        return self.env["ir.actions.act_window"]._for_xml_id(
            "shiftsmart_results.action_shiftsmart_kpi")
