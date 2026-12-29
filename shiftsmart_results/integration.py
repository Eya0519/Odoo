"""ShiftSmart integration: replan work orders after a machine breakdown."""
import copy
import time
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import engine

# Penalty per hour of lateness, by priority (same as the experiments).
PENALTIES = {0: 1, 1: 3, 2: 10}
# Parameters calibrated in the simulator (seeds 101-130).
PARAMS = {"w1": 1.0, "k": 0.5, "w3": 1.0}
# Odoo manufacturing orders only have Normal / Urgent: both urgent levels map to 2.
PRIORITY_MAP = {"0": 0, "1": 2, "2": 2, "3": 2}
NO_DEADLINE_HOURS = 24 * 365


class MrpWorkcenter(models.Model):
    _inherit = "mrp.workcenter"

    equipment_id = fields.Many2one(
        "maintenance.equipment",
        string="ShiftSmart machine",
        help="The machine of this work center. A breakdown request on this "
             "machine replans the work orders of this work center.",
    )


class ShiftSmartRun(models.Model):
    _name = "shiftsmart.run"
    _description = "ShiftSmart replanning run"
    _order = "run_date desc, id desc"

    name = fields.Char(required=True)
    run_date = fields.Datetime(default=fields.Datetime.now)
    request_id = fields.Many2one("maintenance.request", string="Maintenance request")
    workcenter_id = fields.Many2one("mrp.workcenter", string="Broken work center")
    breakdown_hours = fields.Float(string="Breakdown (h)")
    orders_count = fields.Integer(string="Orders replanned")
    moved_count = fields.Integer(string="Orders moved")
    late_before = fields.Integer(string="Late orders, Odoo today")
    late_after = fields.Integer(string="Late orders, ShiftSmart")
    tardiness_before = fields.Float(string="Tardiness (h), Odoo today")
    tardiness_after = fields.Float(string="Tardiness (h), ShiftSmart")
    cost_before = fields.Float(string="Cost, Odoo today")
    cost_after = fields.Float(string="Cost, ShiftSmart")
    compute_ms = fields.Float(string="Computing time (ms)")
    late_gain = fields.Integer(string="Late orders avoided", compute="_compute_gain", store=True)
    tardiness_gain = fields.Float(string="Tardiness saved (h)", compute="_compute_gain", store=True)
    cost_gain = fields.Float(string="Cost saved", compute="_compute_gain", store=True)
    line_ids = fields.One2many("shiftsmart.run.line", "run_id", string="Moved orders")

    @api.depends("late_before", "late_after", "tardiness_before", "tardiness_after",
                 "cost_before", "cost_after")
    def _compute_gain(self):
        for run in self:
            run.late_gain = run.late_before - run.late_after
            run.tardiness_gain = run.tardiness_before - run.tardiness_after
            run.cost_gain = run.cost_before - run.cost_after


class ShiftSmartRunLine(models.Model):
    _name = "shiftsmart.run.line"
    _description = "Work order moved by a ShiftSmart run"
    _order = "new_start, id"

    run_id = fields.Many2one("shiftsmart.run", required=True, ondelete="cascade")
    workorder_id = fields.Many2one("mrp.workorder", string="Work order")
    production_id = fields.Many2one("mrp.production", string="Manufacturing order")
    old_workcenter_id = fields.Many2one("mrp.workcenter", string="Was on")
    new_workcenter_id = fields.Many2one("mrp.workcenter", string="Now on")
    old_start = fields.Datetime(string="Old start")
    new_start = fields.Datetime(string="New start")
    new_end = fields.Datetime(string="New end")
    changed = fields.Boolean(string="Moved")


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    def action_shiftsmart_replan(self):
        self.ensure_one()
        if not self.equipment_id:
            raise UserError("Choose the equipment that broke down.")
        if self.maintenance_type != "corrective":
            raise UserError("Only corrective requests (breakdowns) trigger replanning.")
        if not self.duration or self.duration <= 0:
            raise UserError("Set the expected duration of the breakdown, in hours, on the request.")

        broken = self.env["mrp.workcenter"].search(
            [("equipment_id", "=", self.equipment_id.id)], limit=1)
        if not broken:
            raise UserError(
                "Open the work center of this machine and fill its "
                "'ShiftSmart machine' field first.")

        t0 = self.schedule_date or fields.Datetime.now()
        involved = broken | broken.alternative_workcenter_ids
        involved_ids = set(involved.ids)
        Workorder = self.env["mrp.workorder"]
        open_wos = Workorder.search([
            ("workcenter_id", "in", involved.ids),
            ("state", "in", ["pending", "waiting", "ready"]),
        ])
        if not open_wos:
            raise UserError("No unstarted work orders on this work center. Plan some first.")
        running = Workorder.search([
            ("workcenter_id", "in", involved.ids),
            ("state", "=", "progress"),
        ])

        def hours(dt):
            return (dt - t0).total_seconds() / 3600.0

        # Running work orders cannot be interrupted: they block their work center.
        free_at = {wc.id: 0.0 for wc in involved}
        for wo in running:
            if wo.date_finished:
                wc_id = wo.workcenter_id.id
                free_at[wc_id] = max(free_at[wc_id], hours(wo.date_finished))

        ops = []
        for wo in open_wos:
            prod = wo.production_id
            deadline = prod.date_deadline if "date_deadline" in prod._fields else False
            priority = prod.priority if "priority" in prod._fields else "0"
            if deadline:
                due = hours(deadline)
            elif wo.date_finished:
                due = hours(wo.date_finished)      # no deadline: the current plan is the target
            else:
                due = NO_DEADLINE_HOURS
            eligible = [wo.workcenter_id.id]
            for alt in wo.workcenter_id.alternative_workcenter_ids:
                if alt.id in involved_ids and alt.id not in eligible:
                    eligible.append(alt.id)
            ops.append(engine.Op(
                id=wo.id,
                duration=max((wo.duration_expected or 0.0) / 60.0, 0.05),
                due=due,
                priority=PRIORITY_MAP.get(priority, 0),
                machine=wo.workcenter_id.id,
                eligible=eligible,
                orig_start=hours(wo.date_start) if wo.date_start else 0.0,
            ))
        orig_machine = {o.id: o.machine for o in ops}
        old_start_dt = {wo.id: wo.date_start for wo in open_wos}
        old_wc = {wo.id: wo.workcenter_id.id for wo in open_wos}

        # What Odoo does today (orders just wait), then the ShiftSmart plan.
        before = engine.replan(copy.deepcopy(ops), free_at, broken.id,
                               self.duration, method="rightshift")
        started = time.perf_counter()
        after = engine.replan(copy.deepcopy(ops), free_at, broken.id,
                              self.duration, method="shiftsmart", **PARAMS)
        compute_ms = 1000.0 * (time.perf_counter() - started)

        # Odoo would otherwise recompute the end date from the work center calendar
        # (lunch breaks, nights), which creates overlaps with the plan computed here.
        wo_by_id = {wo.id: wo.with_context(bypass_duration_calculation=True) for wo in open_wos}
        # Phase 1: park the orders in distinct far-future slots, so that moving
        # them one by one never creates a temporary overlap in a work center.
        cursor = t0 + timedelta(hours=NO_DEADLINE_HOURS)
        for op in after:
            end = cursor + timedelta(hours=op.duration)
            wo_by_id[op.id].write({"date_start": cursor, "date_finished": end})
            cursor = end + timedelta(hours=1)
        # Phase 2: final positions.
        moved = 0
        for op in after:
            if op.machine != orig_machine[op.id] or abs(op.start - op.orig_start) > 1.0 / 60:
                moved += 1
            wo_by_id[op.id].write({
                "workcenter_id": op.machine,
                "date_start": t0 + timedelta(hours=op.start),
                "date_finished": t0 + timedelta(hours=op.end),
            })

        t_before, t_after = engine.tardiness(before), engine.tardiness(after)
        line_vals = []
        for op in after:
            wo = wo_by_id[op.id]
            line_vals.append((0, 0, {
                "workorder_id": wo.id,
                "production_id": wo.production_id.id,
                "old_workcenter_id": old_wc[op.id],
                "new_workcenter_id": op.machine,
                "old_start": old_start_dt[op.id],
                "new_start": t0 + timedelta(hours=op.start),
                "new_end": t0 + timedelta(hours=op.end),
                "changed": op.machine != orig_machine[op.id]
                           or abs(op.start - op.orig_start) > 1.0 / 60,
            }))
        run = self.env["shiftsmart.run"].create({
            "name": "%s - %s" % (self.name or "Breakdown", self.equipment_id.name),
            "request_id": self.id,
            "workcenter_id": broken.id,
            "breakdown_hours": self.duration,
            "orders_count": len(ops),
            "moved_count": moved,
            "late_before": engine.late_count(before),
            "late_after": engine.late_count(after),
            "tardiness_before": t_before,
            "tardiness_after": t_after,
            "cost_before": engine.cost(before, PENALTIES),
            "cost_after": engine.cost(after, PENALTIES),
            "compute_ms": compute_ms,
            "line_ids": line_vals,
        })
        return {
            "type": "ir.actions.act_window",
            "name": "ShiftSmart result",
            "res_model": "shiftsmart.run",
            "res_id": run.id,
            "view_mode": "form",
            "target": "current",
        }
