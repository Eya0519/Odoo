from odoo import fields, models


class ShiftSmartResult(models.Model):
    _name = "shiftsmart.result"
    _description = "ShiftSmart simulation result"

    name = fields.Char(string="Strategy", required=True)
    late_orders = fields.Integer(string="Late orders")
    tardiness = fields.Float(string="Total tardiness (h)")
    scenario = fields.Char(string="Scenario")