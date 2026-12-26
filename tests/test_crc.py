"""The checksum of a packet, on MicroPython (unix port).

simple485-remastered checks the same values in its own tests, so the two libraries understand each other.

Usage: micropython tests/test_crc.py
"""

import binascii
import sys

sys.path.insert(0, "src")


class Pin:
    OUT = 1

    def __init__(self, *args):
        pass

    def on(self):
        pass

    def off(self):
        pass


class Logger:
    def getLevel(self):
        return 50

    def debug(self, message):
        pass

    info = debug


class Module:
    pass


machine = Module()
machine.Pin = Pin
sys.modules["machine"] = machine

logging = Module()
logging.INFO = 20
logging.DEBUG = 10
logging.getLogger = lambda name, level: Logger()
sys.modules["logging"] = logging

from simple485_remastered_micro import CRC_START, Simple485Remastered, update_crc  # noqa: E402

# (source, destination, transaction ID, payload) and the whole packet.
PACKETS = [
    ((0, 3, 7, "0b"), "0a0a0a0103000701020f4b03f814040a0a"),
    ((0, 255, 0, "1501fe"), "0a0a0a01ff000003021ea50fe1f01e035a10040a0a"),
]

# Payloads from 3 to 0 with transaction ID 7, whose CRC has bytes that also mean something else in a packet.
CRC_WITH_CONTROL_CHARACTERS = {
    "007a": 0x0052,
    "0168": 0x0110,
    "006b": 0x0242,
    "0179": 0x0300,
    "0058": 0x0472,
    "0069": 0x2200,
    "004a": 0x3601,
    "002f": 0x0A02,
    "000c": 0x1E03,
    "00e5": 0x7204,
}

FOOTER_LENGTH = len(b"\x04\n\n")


def node(address):
    return Simple485Remastered(
        interface=None, interface_baudrate=9600, address=address, transmit_mode_pin=0, transceiver_toggle_time_ms=1
    )


def packet(source, destination, payload, transaction_id):
    bus = node(source)
    bus.send_message(destination, payload, transaction_id)
    return bus._output_messages[0][0]


def decode(data, address=3):
    bus = node(address)
    for value in data:
        bus._process_byte(bytes([value]))
    return [bus.read() for _ in range(bus.available())]


def test_check_value_of_crc_16_ccitt_false():
    assert update_crc(CRC_START, b"123456789") == 0x29B1
    assert update_crc(update_crc(CRC_START, b"1234"), b"56789") == 0x29B1


def test_packets_on_the_wire():
    for (source, destination, transaction_id, payload), expected in PACKETS:
        data = packet(source, destination, binascii.unhexlify(payload), transaction_id)
        assert binascii.hexlify(data).decode() == expected
        (message,) = decode(binascii.unhexlify(expected))
        assert message.src_address == source
        assert message.transaction_id == transaction_id
        assert binascii.hexlify(message.payload).decode() == payload


def test_crc_bytes_may_equal_control_characters():
    for payload, crc in CRC_WITH_CONTROL_CHARACTERS.items():
        data = packet(3, 0, binascii.unhexlify(payload), 7)
        assert data[-FOOTER_LENGTH - 2 : -FOOTER_LENGTH] == crc.to_bytes(2, "big")
        assert [binascii.hexlify(message.payload).decode() for message in decode(data * 2, address=0)] == [payload] * 2


def test_wrong_crc_does_not_cost_the_next_packet():
    good = packet(0, 3, b"\x0b", 7)
    # Its low byte looks like the start of a packet.
    broken = good[: -FOOTER_LENGTH - 2] + b"\xff\x01"
    assert [message.payload for message in decode(broken + good)] == [b"\x0b"]


def test_any_changed_byte_is_noticed():
    good = packet(0, 3, b"\x0b", 7)
    assert len(decode(good)) == 1
    for position in range(good.index(b"\x01"), len(good) - FOOTER_LENGTH):
        for change in range(1, 256):
            damaged = bytearray(good)
            damaged[position] ^= change
            assert decode(damaged) == []


failed = 0
for name, test in sorted(globals().items()):
    if name.startswith("test_"):
        try:
            test()
            print("ok  ", name)
        except Exception as e:
            failed += 1
            print("FAIL", name)
            sys.print_exception(e)
sys.exit(1 if failed else 0)
