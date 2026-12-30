import asyncio
import logging
import unittest
import zlib
from unittest import mock

import support  # noqa: F401

from capture import kprobe
from capture.pad_probe import PadEvent, parse_pad_line
from capture.report_probe import parse_report_line
from device.direct_pad import (
    FORMATS,
    DirectPad,
    PadFormat,
    scaled_dualshock_report,
    scaled_dualshock_usb_report,
    scaled_step,
    scaled_switch_report,
)
from device.virtual_pad import VirtualPad
from vibration.pads import Pad, PadEnhancer
from vibration.test_signal import TestSignal
from vibration.timeline import OUTPUT

XBOX = {"index": 1, "vendor": 0x045E, "product": 0x0B13}
DS4 = {"index": 2, "vendor": 0x054C, "product": 0x05C4}
PRO = {"index": 1, "vendor": 0x057E, "product": 0x2009}
DECK = {"index": 0, "vendor": 0x28DE, "product": 0x1205}
NOVA = {"index": 0, "vendor": 0x28DE, "product": 0x12F0}


class FakePad:
    def __init__(self, index: int) -> None:
        self.index = index
        self.calls = []

    def play(self, strong: int, weak: int) -> None:
        self.calls.append((strong, weak))

    def stop(self) -> None:
        self.calls.append("stop")

    def close(self) -> None:
        self.calls.append("close")


class FakeDirect:
    connected = {0x10, 0x11}

    @property
    def available(self) -> bool:
        return self.format.report_id in self.connected

    def __init__(self, pad_format: PadFormat) -> None:
        self.format = pad_format
        self.reports = []

    def write(self, report: bytes) -> None:
        self.reports.append(report)

    def close(self) -> None:
        self.reports.append("close")


class SwitchPadTests(unittest.TestCase):
    # What Steam sent to a real pad for 100%, 30% and 5% rumble, and for a stop.
    FULL, THIRD, LOW, STOP = (bytes([0x10, 3]) + bytes.fromhex(side) * 2 + bytes(39)
                              for side in ("74c83d72", "745abd56", "7416bd45", "00014040"))

    def test_scaling_matches_what_steam_sends_for_that_strength(self) -> None:
        self.assertEqual(scaled_step(100, -10), 47)
        for gain_db, expected in ((-10.46, 45), (-26, 11)):
            self.assertAlmostEqual(scaled_step(100, gain_db), expected, delta=1)
        self.assertEqual(scaled_step(100, 24), 100)
        self.assertEqual(scaled_step(3, -24), 1)

    def test_no_gain_and_stops_change_nothing(self) -> None:
        for report in (self.FULL, self.THIRD, self.LOW, self.STOP):
            self.assertEqual(scaled_switch_report(report, 0), report)
        self.assertEqual(scaled_switch_report(self.STOP, 12), self.STOP)

    def test_frequencies_and_the_rest_are_kept(self) -> None:
        out = scaled_switch_report(self.FULL, -12)
        self.assertEqual((out[:3], out[4] & 0x7F, out[10:]), (self.FULL[:3], 0x3D, self.FULL[10:]))
        self.assertEqual(out[2:6], out[6:10])
        self.assertLess(out[3], self.FULL[3])

    def test_trace_line_gives_the_whole_report(self) -> None:
        line = (b"  HIDAPI Rumble-215 [001] d.... 1.5: report: (__hid_hw_output_report+0x0/0x90) length=49 "
                b"id=16 d={" + b",".join(hex(b).encode() for b in self.FULL[:10]) + b"}")
        self.assertEqual(parse_report_line(line), (215, self.FULL))

    def test_reports_are_corrected_only_while_switched_on(self) -> None:
        settings = {"pads": {"057e:2009": {"enhance": False, "gain_db": -12}}}
        enhancer = PadEnhancer(mock.Mock(), lambda: settings, logging.getLogger("test"), FakePad, FakeDirect)
        enhancer.connect([NOVA, PRO])
        pad = enhancer.pads[1]
        enhancer.handle_report(self.FULL)
        self.assertEqual((pad.direct.reports, enhancer.direct_enabled), ([], False))
        pad.forced = True
        enhancer.handle_report(self.FULL)
        self.assertEqual((pad.direct.reports, enhancer.direct_enabled), ([scaled_switch_report(self.FULL, -12)], True))
        pad.forced = None
        settings["pads"]["057e:2009"]["enhance"] = True
        enhancer.handle(PadEvent(1, "upload", 1, 0, strong=20000))
        enhancer.handle(PadEvent(1, "play", 1, 0, value=1))
        self.assertEqual(pad.output.calls, [])

    def test_two_equal_pads_go_through_steam(self) -> None:
        enhancer = PadEnhancer(mock.Mock(), dict, logging.getLogger("test"), FakePad, FakeDirect)
        enhancer.connect([PRO, {**PRO, "index": 2}])
        self.assertEqual([pad.direct for pad in enhancer.pads.values()], [None, None])


    def test_a_report_without_rumble_is_left_alone(self) -> None:
        empty = bytes([0x10]) + bytes(48)
        self.assertEqual(scaled_switch_report(empty, 12), empty)


class ClosedPadTests(unittest.TestCase):
    def test_a_late_rumble_does_not_open_a_removed_pad_again(self) -> None:
        with mock.patch("os.open") as opened:
            pad = VirtualPad(1)
            pad.close()
            pad.play(1, 1)
            direct = DirectPad(FORMATS[0])
            direct.close()
            direct.write(b"a")
        opened.assert_not_called()


class PadTestSignalTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_second_stop_while_the_pad_settles_leaves_the_enhancement_on(self) -> None:
        signal = TestSignal(mock.Mock(), mock.Mock(), logging.getLogger("test"))
        pad = Pad(1, "054c:05c4", mock.Mock())
        values = {"gain_db": 0, "rumble_low": 50, "rumble_high": 50, "duration_ms": 10_000}
        with mock.patch("vibration.test_signal.VirtualPad"), mock.patch("vibration.test_signal.PAD_SETTLE_S", 0.05):
            await signal.play_on_pad(values, pad)
            self.assertIs(pad.forced, False)
            await asyncio.sleep(0.01)
            first = asyncio.create_task(signal.stop())
            await asyncio.sleep(0.01)
            await signal.stop()
            await first
        self.assertIsNone(pad.forced)


class DualShockTests(unittest.TestCase):
    # What Steam sent to a real pad for 100% rumble.
    FULL = bytes.fromhex("11c400010000ffff00ffff00") + bytes(66)

    def test_motors_are_scaled_and_the_checksum_fits(self) -> None:
        out = scaled_dualshock_report(self.FULL, -12)
        self.assertEqual((out[6], out[7], len(out)), (64, 64, 78))
        # Header and report together with their checksum always leave this remainder.
        self.assertEqual(zlib.crc32(b"\xa2" + out), 0x2144DF1C)

    def test_usb_report_is_scaled_without_a_checksum(self) -> None:
        # What Steam sent for 100% rumble over a cable.
        full = bytes.fromhex("05010000ffff00ffff000000") + bytes(20)
        self.assertEqual(scaled_dualshock_usb_report(full, -12), full[:4] + b"\x40\x40" + full[6:])

    def test_the_connected_kind_of_the_same_controller_is_used(self) -> None:
        enhancer = PadEnhancer(mock.Mock(), dict, logging.getLogger("test"), FakePad, FakeDirect)
        for connected in (0x11, 0x05):
            with mock.patch.object(FakeDirect, "connected", {connected}):
                enhancer.connect([DS4])
                self.assertEqual(enhancer.pads[2].direct.format.report_id, connected)

    def test_a_controller_that_came_back_is_opened_again(self) -> None:
        pad = DirectPad(FORMATS[0])
        gone = OSError(19, "No such device")
        with (mock.patch.object(DirectPad, "_path", return_value="pad"), mock.patch("os.close"),
              mock.patch("os.open", side_effect=[3, 4, 5]) as opened,
              mock.patch("os.write", side_effect=[1, gone, 1, gone, gone]) as written):
            pad.write(b"a")
            pad.write(b"b")
            self.assertEqual([call.args for call in written.call_args_list], [(3, b"a"), (3, b"b"), (4, b"b")])
            with self.assertRaises(OSError):
                pad.write(b"c")
            self.assertEqual(opened.call_count, 3)

    def test_light_only_and_silent_reports_are_left_alone(self) -> None:
        light = self.FULL[:3] + b"\x02" + self.FULL[4:]
        silent = self.FULL[:6] + bytes(2) + self.FULL[8:]
        for report in (light, silent):
            self.assertIs(scaled_dualshock_report(report, -12), report)
        self.assertIs(scaled_dualshock_report(self.FULL, 6), self.FULL)

    def test_each_controller_gets_only_its_own_reports(self) -> None:
        own = {"enhance": True, "gain_db": -12}
        settings = {"pads": {"057e:2009": own, "054c:05c4": own}}
        enhancer = PadEnhancer(mock.Mock(), lambda: settings, logging.getLogger("test"), FakePad, FakeDirect)
        enhancer.connect([PRO, DS4])
        enhancer.handle_report(self.FULL)
        self.assertEqual([len(enhancer.pads[i].direct.reports) for i in (1, 2)], [0, 1])

    def test_probe_keeps_only_known_reports(self) -> None:
        self.assertEqual(kprobe.pad_reports("x86_64").probes[0].filter,
                         "(id == 16 && length == 49) || (id == 16 && length == 64) || "
                         "(id == 5 && length == 32) || (id == 17 && length == 78)")
        self.assertEqual(len({f.report_id for f in FORMATS}), len(FORMATS))


class PadLineTests(unittest.TestCase):
    def test_lines_are_decoded(self) -> None:
        head = b'  wine device-1-812 [004] d.... 12.345678: '
        upload = head + (b'upload: (uinput_dev_upload_effect+0x0/0x90) pad="Microsoft X-Box 360 pad 1" id=2 '
                         b'strong=65535 weak=0')
        self.assertEqual(parse_pad_line(upload), PadEvent(812, "upload", 1, 2, 65535, 0))
        play = head + (b'play: (uinput_dev_event+0x0/0x40 [uinput]) pad="Microsoft X-Box 360 pad 0" type=21 '
                       b'id=2 value=1')
        self.assertEqual(parse_pad_line(play), PadEvent(812, "play", 0, 2, value=1))
        self.assertIsNone(parse_pad_line(head + b'play: (uinput_dev_event+0x0/0x40) pad="Other" type=21 id=2 value=1'))

    def test_probe_reads_the_registers_of_each_processor(self) -> None:
        for machine, device, effect in (("x86_64", "%di", "%si"), ("aarch64", "%x0", "%x1")):
            upload = kprobe.virtual_pad_rumble(machine).probes[0].arguments
            self.assertIn(f"pad=+0(+0({device})):string id=+2({effect}):s16", upload)
        play = kprobe.virtual_pad_rumble("aarch64").probes[1]
        self.assertTrue(play.arguments.endswith("type=%x1:u32 id=%x2:s32 value=%x3:s32"))
        self.assertEqual(play.filter, "type == 21")


class PadEnhancerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = {"pads": {"045e:0b13": {"enhance": True, "gain_db": -6}, "057e:2009": {"enhance": True, "gain_db": -12}}}
        self.timeline = mock.Mock()
        self.enhancer = PadEnhancer(self.timeline, lambda: self.settings, logging.getLogger("test"), FakePad, FakeDirect)
        self.enhancer.connect([NOVA, XBOX])
        self.recorded = []
        self.enhancer.on_game_rumble = lambda r: self.recorded.append((r.left, r.right))

    @property
    def calls(self) -> list:
        return self.enhancer.pads[1].output.calls

    def _game(self, kind: str, effect: int = 0, **fields: int) -> None:
        self.enhancer.handle(PadEvent(1, kind, 1, effect, **fields))

    def test_built_in_controllers_are_left_to_their_own_path(self) -> None:
        self.assertEqual(list(self.enhancer.pads), [1])
        self.enhancer.connect([DECK])
        self.assertEqual(self.enhancer.pads, {})
        self.assertFalse(self.enhancer.enabled)

    def test_rumble_is_answered_at_the_pads_gain_and_stopped_with_the_game(self) -> None:
        self._game("upload", strong=20000, weak=60000)
        self.assertEqual(self.calls, [])
        self._game("play", value=1)
        self._game("play", value=0)
        self.assertEqual(self.calls, [(10024, 30071), "stop"])
        self.assertEqual(self.recorded, [(20000, 60000), (0, 0)])

    def test_the_effect_started_last_counts_and_any_stop_ends_it(self) -> None:
        self._game("upload", 0, strong=40000)
        self._game("upload", 1, strong=20000)
        self._game("play", 0, value=1)
        self._game("play", 1, value=1)
        self._game("erase", 0)
        self._game("play", 1, value=0)
        self.assertEqual(self.calls, [(20047, 0), (10024, 0), "stop"])

    def test_nothing_is_sent_while_off_or_at_zero_gain(self) -> None:
        for own in ({"enhance": False, "gain_db": -6}, {"enhance": True, "gain_db": 0}, {}):
            self.settings["pads"]["045e:0b13"] = own
            self._game("upload", strong=20000)
            self._game("play", value=1)
            self._game("play", value=0)
        self.assertEqual(self.calls, [])
        self.assertNotIn(OUTPUT, [c.args[0] for c in self.timeline.add.call_args_list])

    def test_settings_return_with_the_pad_even_under_another_number(self) -> None:
        self.enhancer.connect([NOVA])
        self.assertFalse(self.enhancer.enabled)
        self.enhancer.connect([{**XBOX, "index": 0}, {**NOVA, "index": 1}])
        self.assertEqual(self.enhancer.gain_db(self.enhancer.pads[0]), -6)

    def test_a_removed_pad_is_closed_and_a_kept_one_is_not(self) -> None:
        output = self.enhancer.pads[1].output
        self.enhancer.connect([NOVA, XBOX])
        self.assertIs(self.enhancer.pads[1].output, output)
        self.enhancer.connect([NOVA])
        self.assertEqual(output.calls, ["close"])


if __name__ == "__main__":
    unittest.main()
