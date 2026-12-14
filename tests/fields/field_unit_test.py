import unittest
from bluetti_bt_lib import get_unit, FieldName


class TestFieldUnit(unittest.TestCase):
    def test_field_with_unit(self):
        field = get_unit(FieldName.AC_INPUT_VOLTAGE)
        self.assertIsNotNone(field)

    def test_field_without_unit(self):
        field = get_unit(FieldName.CTRL_AC)
        self.assertIsNone(field)

    def test_charger_2_charging_settings(self):
        # Both are reported in the app's own units, so Home Assistant can show
        # them next to the readings it already has.
        self.assertEqual(get_unit(FieldName.CHARGING_VOLTAGE), "V")
        self.assertEqual(get_unit(FieldName.CHARGING_POWER), "W")

    def test_battery_readings(self):
        self.assertEqual(get_unit(FieldName.BATTERY_TEMPERATURE), "°C")
        self.assertEqual(get_unit(FieldName.BATTERY_VOLTAGE), "V")
        self.assertEqual(get_unit(FieldName.BATTERY_CURRENT), "A")
        self.assertEqual(get_unit(FieldName.BATTERY_POWER), "W")
