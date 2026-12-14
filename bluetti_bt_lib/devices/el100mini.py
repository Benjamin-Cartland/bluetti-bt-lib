from decimal import Decimal

from ..enums import EcoMode, DisplayMode, ChargingMode, WorkingModeV2
from ..fields import (
    FieldName,
    UIntField,
    NumberField,
    SelectField,
    SwitchField,
    OneWaySwitchField,
    DecimalField,
    VersionField,
    SwapStringField,
    OffsetIntField,
    SignedDecimalField,
)
from ..base_devices import BaseDeviceV2


class EL100mini(BaseDeviceV2):
    def __init__(self):
        super().__init__(
            [
                DecimalField(FieldName.TIME_REMAINING, 104, 0, 1 / Decimal(60)),
                UIntField(FieldName.DC_OUTPUT_POWER, 140),
                UIntField(FieldName.AC_OUTPUT_POWER, 142),
                UIntField(FieldName.DC_INPUT_POWER, 144),
                UIntField(FieldName.AC_INPUT_POWER, 146),
                # Battery power, W, magnitude only (charge or discharge).
                # Discharging it tracks pack voltage x current (88 W against
                # 92 W). Charging it reads nearer AC input minus AC output
                # (281 W against 289 W) than voltage x current (241 W).
                UIntField(FieldName.BATTERY_POWER, 148),
                DecimalField(FieldName.AC_INPUT_VOLTAGE, 1314, 1),
                DecimalField(FieldName.AC_INPUT_CURRENT, 1315, 1),
                # 1511 mirrors the grid input on this family, the real AC
                # output is 1431.
                DecimalField(FieldName.AC_OUTPUT_VOLTAGE, 1431, 1),
                # UPS working mode: V2 portables keep it at 2005 and use
                # different values than the V1 UpsMode register (3001).
                SelectField(FieldName.CTRL_UPS_MODE, 2005, WorkingModeV2),
                # UPS grid-charge enable; the AC300 exposes the same function
                # as ctrl_grid_charge_on (register 3011 there).
                SwitchField(FieldName.CTRL_GRID_CHARGE_ON, 2008),
                SwitchField(FieldName.CTRL_AC, 2011),
                SwitchField(FieldName.CTRL_DC, 2012),
                # Power off: no standby on this model either, so 2013 only
                # shuts it down. Word 1 confirmed on an Elite 100 V2; the
                # control is the same here, so it was not swept separately.
                # Already inside the 2005+10 block.
                OneWaySwitchField(FieldName.CTRL_POWER_OFF, 2013, action_value=1),
                SwitchField(FieldName.CTRL_ECO_DC, 2014),
                SelectField(FieldName.CTRL_ECO_TIME_MODE_DC, 2015, EcoMode),
                # Eco auto-off thresholds, ranged as the app does.
                NumberField(FieldName.CTRL_ECO_MIN_POWER_DC, 2016, 1, 5, 20, 1),
                SwitchField(FieldName.CTRL_ECO_AC, 2017),
                SelectField(FieldName.CTRL_ECO_TIME_MODE_AC, 2018, EcoMode),
                NumberField(FieldName.CTRL_ECO_MIN_POWER_AC, 2019, 1, 10, 40, 1),
                SelectField(FieldName.CTRL_CHARGING_MODE, 2020, ChargingMode),
                SwitchField(FieldName.CTRL_POWER_LIFTING, 2021),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_START,
                    2022,
                    1,
                    5,
                    100,
                    1,
                ),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_END,
                    2023,
                    1,
                    5,
                    100,
                    1,
                ),
                SelectField(FieldName.CTRL_DISPLAY_TIMEOUT, 2067, DisplayMode),
                # Pack voltage, 0.01 V. 34.1 V full and idle, sagging to
                # 33.3 V over 5 min at 2.8 A, rising to 35.3 V on charge.
                DecimalField(FieldName.BATTERY_VOLTAGE, 6111, 2),
                # Pack current, signed mA: negative while charging (-7.1 A at
                # a 360 W AC input), positive while discharging (+2.8 A
                # carrying a 75 W AC load).
                SignedDecimalField(FieldName.BATTERY_CURRENT, 6112, 3),
                # Pack temperature, degrees C plus 40 (raw - 40), as on the
                # EP2000's pack item block. Follows the room over days, rose
                # 34 to 38 C in 12 min of a 700 W charge and fell back after.
                # Which sensor it is (cells or BMS board) is not known.
                OffsetIntField(
                    FieldName.BATTERY_TEMPERATURE, 6115, offset=-40, min=-40, max=120
                ),
                VersionField(FieldName.VER_BMS, 6175),
                SwapStringField(FieldName.WIFI_NAME, 12002, 16),
            ],
        )
