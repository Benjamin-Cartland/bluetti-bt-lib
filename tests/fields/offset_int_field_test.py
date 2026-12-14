import unittest

from bluetti_bt_lib.fields import FieldName, OffsetIntField


class TestOffsetIntField(unittest.TestCase):
    def setUp(self):
        self.field = OffsetIntField(
            FieldName.BATTERY_TEMPERATURE, 6115, offset=-40, min=-40, max=120
        )

    def test_parse_removes_the_offset(self):
        self.assertEqual(self.field.parse((76).to_bytes(2, "big")), 36)

    def test_parse_reaches_below_zero(self):
        self.assertEqual(self.field.parse((30).to_bytes(2, "big")), -10)

    def test_in_range_uses_the_offset_value(self):
        self.assertTrue(self.field.in_range(-40))
        self.assertTrue(self.field.in_range(120))
        self.assertFalse(self.field.in_range(-41))
        self.assertFalse(self.field.in_range(121))

    def test_no_limits_accepts_anything(self):
        field = OffsetIntField(FieldName.BATTERY_TEMPERATURE, 6115, offset=-40)
        self.assertTrue(field.in_range(1000))


if __name__ == "__main__":
    unittest.main()
