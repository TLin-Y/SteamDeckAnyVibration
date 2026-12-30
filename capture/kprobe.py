import os
from dataclasses import dataclass
from pathlib import Path

from device.controller import (
    ID_TRIGGER_HAPTIC_CMD,
    ID_TRIGGER_HAPTIC_PULSE,
    ID_TRIGGER_RUMBLE_CMD,
)
from device.direct_pad import CAPTURED_BYTES, FORMATS

TRACING = Path("/sys/kernel/tracing")
ARGUMENT_REGISTERS = {
    "x86_64": ("%di", "%si", "%dx", "%cx", "%r8"),
    "aarch64": ("%x0", "%x1", "%x2", "%x3", "%x4"),
}
HID_FEATURE_REPORT = 2
EV_FF = 0x15
COMMANDS = (ID_TRIGGER_RUMBLE_CMD, ID_TRIGGER_HAPTIC_CMD, ID_TRIGGER_HAPTIC_PULSE)
BUFFER_KB_PER_CPU = 32


def _write(path: Path, text: str, append: bool = False) -> None:
    # Tracefs files reject the seek Python's append mode does on open, so write through a plain descriptor.
    fd = os.open(path, os.O_WRONLY | (os.O_APPEND if append else os.O_TRUNC))
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Probe:
    event: str
    function: str
    arguments: str
    filter: str | None = None


@dataclass(frozen=True)
class Tracer:
    group: str
    probes: tuple[Probe, ...]

    @property
    def instance(self) -> Path:
        return TRACING / "instances" / self.group

    @property
    def functions(self) -> str:
        return ", ".join(probe.function for probe in self.probes)

    def definition(self, probe: Probe) -> str:
        return f"p:{self.group}/{probe.event} {probe.function} {probe.arguments}"

    def _event_dir(self, probe: Probe) -> Path:
        return self.instance / "events" / self.group / probe.event

    def remove(self) -> None:
        for probe in self.probes:
            if (self._event_dir(probe) / "enable").exists():
                _write(self._event_dir(probe) / "enable", "0")
        if self.instance.is_dir():
            self.instance.rmdir()
        installed = (TRACING / "kprobe_events").read_text()
        for probe in self.probes:
            if f":{self.group}/{probe.event} " in installed:
                _write(TRACING / "kprobe_events", f"-:{self.group}/{probe.event}\n", append=True)

    def install(self) -> Path:
        self.remove()
        for probe in self.probes:
            _write(TRACING / "kprobe_events", self.definition(probe) + "\n", append=True)
        self.instance.mkdir()
        _write(self.instance / "trace_clock", "mono")
        _write(self.instance / "buffer_size_kb", str(BUFFER_KB_PER_CPU))
        for probe in self.probes:
            if probe.filter:
                _write(self._event_dir(probe) / "filter", probe.filter)
            _write(self._event_dir(probe) / "enable", "1")
        return self.instance / "trace_pipe"


def controller_commands(machine: str) -> Tracer:
    """The commands Steam sends to the built-in controller (the report id is the buffer's first byte)."""
    _, _, buffer, _, report_type = ARGUMENT_REGISTERS[machine]
    commands = " || ".join(f"cmd == {c}" for c in COMMANDS)
    return Tracer("anyvibration", (Probe(
        "hidreq", "__hid_hw_raw_request",
        f"rtype={report_type}:u32 cmd=+1({buffer}):u8 d=+1({buffer}):x8[11]",
        f"({commands}) && rtype == {HID_FEATURE_REPORT}",
    ),))


def virtual_pad_rumble(machine: str) -> Tracer:
    """The rumble games send to the virtual pads Steam creates. Offsets are those of struct ff_effect."""
    device, second, third, fourth, _ = ARGUMENT_REGISTERS[machine]
    pad = f"pad=+0(+0({device})):string"
    return Tracer("anyvibration_pads", (
        Probe("upload", "uinput_dev_upload_effect",
              f"{pad} id=+2({second}):s16 strong=+16({second}):u16 weak=+18({second}):u16"),
        Probe("play", "uinput_dev_event", f"{pad} type={second}:u32 id={third}:s32 value={fourth}:s32",
              f"type == {EV_FF}"),
        Probe("erase", "uinput_dev_erase_effect", f"{pad} id={second}:s32"),
    ))


def pad_reports(machine: str) -> Tracer:
    """The rumble reports Steam writes to the controllers in FORMATS."""
    _, buffer, length, _, _ = ARGUMENT_REGISTERS[machine]
    wanted = " || ".join(f"(id == {f.report_id} && length == {size})" for f in FORMATS for size in f.lengths)
    return Tracer("anyvibration_reports", (Probe(
        "report", "__hid_hw_output_report",
        f"length={length}:u32 id=+0({buffer}):u8 d=+0({buffer}):x8[{CAPTURED_BYTES}]", wanted,
    ),))
