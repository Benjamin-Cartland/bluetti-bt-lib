import struct

from . import DeviceField, FieldName


class OffsetIntField(DeviceField):
    """A 16-bit register holding a reading plus a fixed offset.

    BLUETTI sends temperatures as degrees C plus 40, so the value is raw - 40.
    """

    def __init__(
        self,
        name: FieldName,
        address: int,
        offset: int,
        min: int | None = None,
        max: int | None = None,
    ):
        super().__init__(name, address, 1)
        self.offset = offset
        self.min = min
        self.max = max

    def parse(self, data: bytes) -> int:
        return struct.unpack("!H", data)[0] + self.offset

    def in_range(self, value: int) -> bool:
        if self.min is not None and value < self.min:
            return False
        if self.max is not None and value > self.max:
            return False
        return True
