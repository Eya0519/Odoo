from datetime import datetime, timedelta
env = env  # noqa
now = datetime(2026, 11, 25, 8, 0)
WC = env["mrp.workcenter"]
Eq = env["maintenance.equipment"]
eq = Eq.create({"name": "SS Machine A"})
a = WC.create({"name": "SS Line A", "equipment_id": eq.id})
b = WC.create({"name": "SS Line B"})
a.alternative_workcenter_ids = [(4, b.id)]
b.alternative_workcenter_ids = [(4, a.id)]
prod_model = env["product.product"].create({"name": "SS Widget", "type": "product"})
bom = env["mrp.bom"].create({
    "product_tmpl_id": prod_model.product_tmpl_id.id, "product_qty": 1,
    "operation_ids": [(0, 0, {"name": "Assemble", "workcenter_id": a.id, "time_cycle_manual": 120})],
})
mos = []
for i in range(6):
    mo = env["mrp.production"].create({
        "product_id": prod_model.id, "bom_id": bom.id, "product_qty": 1,
        "date_deadline": now + timedelta(hours=3 + 1.5 * i),
        "priority": "1" if i == 5 else "0",
    })
    mo.action_confirm()
    mo.button_plan()
    mos.append(mo)
wos = env["mrp.workorder"].search([("production_id", "in", [m.id for m in mos])], order="id")
print("workorders", len(wos), [(w.workcenter_id.name, str(w.date_start), w.state) for w in wos])
req = env["maintenance.request"].create({
    "name": "Breakdown A", "equipment_id": eq.id, "maintenance_type": "corrective",
    "duration": 4.0, "schedule_date": min(w.date_start for w in wos if w.date_start),
})
print("dur_expected", [(w.id, w.duration_expected) for w in wos])
res = req.action_shiftsmart_replan()
print(res["type"], res["res_model"], res["view_mode"])
run=env["shiftsmart.run"].browse(res["res_id"])
print("gains", run.late_gain, run.tardiness_gain, run.cost_gain)
for l in run.line_ids: print(" line", l.production_id.name, l.old_workcenter_id.name, "->", l.new_workcenter_id.name, l.new_start, l.changed)
print(bool(env["shiftsmart.run"].get_view(view_type="form")["arch"]))
wos.invalidate_recordset()
print("dur_expected after", [(w.id, w.duration_expected) for w in wos])
print("after", [(w.workcenter_id.name, str(w.date_start), str(w.date_finished)) for w in wos])
for r in env["shiftsmart.run"].search([]):
    print(r.read(["name","orders_count","moved_count","late_before","late_after","tardiness_before","tardiness_after","cost_before","cost_after","compute_ms"]))
by={}
for w in wos:
    by.setdefault(w.workcenter_id.name,[]).append((w.date_start,w.date_finished))
ok=True
for k,v in by.items():
    v.sort()
    for x,y in zip(v,v[1:]):
        if y[0]<x[1]: ok=False
print("NO OVERLAP" if ok else "OVERLAP!")
env.cr.rollback()
