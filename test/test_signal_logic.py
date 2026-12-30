import logging
import struct
import types
import unittest

import support  # noqa: F401

from capture import kprobe
from capture.commands import Rumble, describe, parse_trace_line, rumble
from device.controller import LEFT, RIGHT, Controller, VirtualDeckController
from device.motion_meter import FROZEN_REPORTS, SAMPLES_PER_POINT, VibrationLevel
from vibration.enhancer import MIN_GAIN_DB, Enhancer, tone_gain_db
from vibration.finder import best_frequency, fine_frequencies
from vibration.replay import energy_average_db

GAME_RUMBLE = bytes([0xEB, 9]) + struct.pack("<BHHHbb", 1, 8000, 29491, 52428, 5, 5)
TRACE_LINE = (b"  steam-99 [002] d.... 12345.678901: hidreq: (__hid_hw_raw_request+0x4/0x100) "
              b"rtype=2 cmd=235 d={" + b",".join(hex(b).encode() for b in GAME_RUMBLE) + b"}")


class CommandTests(unittest.TestCase):
    def test_trace_line_gives_timestamp_and_command(self) -> None:
        stamp, command = parse_trace_line(TRACE_LINE)
        self.assertEqual(stamp, 12345.678901)
        self.assertEqual(command, GAME_RUMBLE)
        self.assertIsNone(parse_trace_line(b"unrelated line"))

    def test_rumble_command_is_decoded(self) -> None:
        self.assertEqual(rumble(GAME_RUMBLE), Rumble(1, 8000, 29491, 52428, 5, 5))
        self.assertIsNone(rumble(bytes([0xEA, 22]) + bytes(22)))
        expected = "rumble left=29491 right=52428 intensity=8000 gain=5/5 type=1"
        self.assertEqual(describe(GAME_RUMBLE), expected)

    def test_tone_command_is_described(self) -> None:
        tone = bytes([0xEA, 19]) + struct.pack("<BBBbHh", 2, 3, 0, -18, 130, 1000) + bytes(11)
        self.assertEqual(describe(tone), "haptic side=2 tone freq=130 dur=1000ms gain=-18 ui=0")
        self.assertIsNone(describe(bytes([0x01, 0])))


class EnhancerTests(unittest.TestCase):
    def test_strength_maps_to_gain_offset(self) -> None:
        self.assertEqual(tone_gain_db(2, 0xFFFF), 2)
        self.assertEqual(tone_gain_db(2, 0xFFFF // 2), -4)
        self.assertEqual(tone_gain_db(2, 6554), -18)
        self.assertIsNone(tone_gain_db(2, 0))
        self.assertEqual(tone_gain_db(0, 1), MIN_GAIN_DB)

    def test_equal_sides_still_get_one_tone_each(self) -> None:
        # The firmware's "side 2" is not both sides: measured 16 dB weaker than one tone per side.
        tones = []
        controller = Controller(None)
        controller.tone = lambda side, *_: tones.append(side)
        handle = types.SimpleNamespace(get=lambda: controller, reset=lambda: None)
        timeline = types.SimpleNamespace(add=lambda *args: None)
        settings = {"enhance": True, "freq": 125, "gain_db": 0}
        enhancer = Enhancer(handle, timeline, lambda: settings, logging.getLogger("test"))
        enhancer.handle(Rumble(1, 8000, 30000, 30000, 5, 5))
        self.assertEqual(sorted(tones), sorted([LEFT, RIGHT]))

    def test_stock_frequency_resends_the_rumble_with_gain_and_skips_its_copy(self) -> None:
        sent = []
        controller = Controller(None)
        controller.rumble = lambda *args: sent.append(args)
        handle = types.SimpleNamespace(get=lambda: controller, reset=lambda: None)
        timeline = types.SimpleNamespace(add=lambda *args: None)
        settings = {"enhance": True, "stock_freq": True, "gain_db": 22}
        enhancer = Enhancer(handle, timeline, lambda: settings, logging.getLogger("test"))
        self.assertTrue(enhancer.handle(Rumble(1, 8000, 29491, 52428, 5, 5)))
        self.assertEqual(sent, [(29491, 52428, 27, 27, 1, 8000)])
        self.assertFalse(enhancer.handle(Rumble(1, 8000, 29491, 52428, 27, 27)))
        self.assertEqual(len(sent), 1)

    def _sent_reports(self, controller_type: type[Controller], gain_db: int, event: Rumble,
                      stock_freq: bool = True) -> list[tuple[int, bytes]]:
        sent = []
        controller = controller_type(None)
        controller.send = lambda report_id, payload: sent.append((report_id, payload))
        handle = types.SimpleNamespace(get=lambda: controller, reset=lambda: None)
        timeline = types.SimpleNamespace(add=lambda *args: None)
        settings = {"enhance": True, "stock_freq": stock_freq, "freq": 125, "gain_db": gain_db}
        Enhancer(handle, timeline, lambda: settings, logging.getLogger("test")).handle(event)
        return sent

    def test_deck_gain_uses_the_firmware_gain(self) -> None:
        sent = self._sent_reports(Controller, 12, Rumble(1, 8000, 29491, 52428, 5, 5))
        self.assertEqual(sent, [(0xEB, struct.pack("<BHHHbb", 1, 8000, 29491, 52428, 17, 17))])

    def test_virtual_deck_gain_scales_the_strength(self) -> None:
        event = Rumble(1, 8000, 20000, 60000, 5, 5)
        for gain_db, left, right in ((-6, 10024, 30071), (6, 39905, 0xFFFF)):
            sent = self._sent_reports(VirtualDeckController, gain_db, event)
            self.assertEqual(sent, [(0xEB, struct.pack("<BHHHbb", 1, 8000, left, right, 0, 0))])

    def test_virtual_deck_never_gets_a_tone_and_leaves_stops_alone(self) -> None:
        sent = self._sent_reports(VirtualDeckController, 6, Rumble(1, 8000, 100, 0, 5, 5), stock_freq=False)
        self.assertEqual([report_id for report_id, _ in sent], [0xEB])
        self.assertEqual(self._sent_reports(VirtualDeckController, 6, Rumble(1, 8000, 0, 0, 5, 5)), [])


class ProbeTests(unittest.TestCase):
    def _definitions(self, machine: str) -> list[str]:
        tracer = kprobe.controller_commands(machine)
        return [tracer.definition(probe) for probe in tracer.probes]

    def test_probe_reads_the_registers_of_each_processor(self) -> None:
        head = "p:anyvibration/hidreq __hid_hw_raw_request "
        self.assertEqual(self._definitions("x86_64"), [head + "rtype=%r8:u32 cmd=+1(%dx):u8 d=+1(%dx):x8[11]"])
        self.assertEqual(self._definitions("aarch64"), [head + "rtype=%x4:u32 cmd=+1(%x2):u8 d=+1(%x2):x8[11]"])


class FinderTests(unittest.TestCase):
    BENCHMARK = {110: -26.3, 115: -24.4, 120: -22.9, 125: -20.9, 130: -23.6, 135: -24.8, 140: -26.3}

    def test_benchmark_curve_peaks_at_125(self) -> None:
        self.assertEqual(best_frequency(self.BENCHMARK), 125)

    def test_lone_point_without_neighbours_is_kept(self) -> None:
        self.assertEqual(best_frequency({100: -30.0, 200: -20.0}), 200)

    def test_fine_sweep_stays_in_range(self) -> None:
        self.assertEqual(fine_frequencies(130), [120, 125, 130, 135, 140])
        self.assertEqual(fine_frequencies(40), [40, 45, 50])


class VibrationLevelTests(unittest.TestCase):
    def test_vibration_gives_a_level(self) -> None:
        level = VibrationLevel()
        ready = [level.add((0, 0, 16384 + (200 if i % 2 else -200))) for i in range(1 + SAMPLES_PER_POINT)]
        self.assertTrue(ready[-1])
        self.assertIsNotNone(level.value)
        self.assertLess(level.value, -30)

    def test_frozen_sensor_gives_gaps_then_reports_frozen(self) -> None:
        level = VibrationLevel()
        values = [level.value for _ in range(FROZEN_REPORTS + 1) if level.add((5, 5, 16384))]
        self.assertTrue(values)
        self.assertTrue(all(v is None for v in values))
        self.assertTrue(level.frozen)

    def test_energy_average_weights_loud_points(self) -> None:
        self.assertEqual(energy_average_db([-20.0, -20.0]), -20.0)
        self.assertGreater(energy_average_db([-20.0, -60.0]), -24.0)


if __name__ == "__main__":
    unittest.main()
