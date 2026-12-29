"""Describe one requested Xbox rumble pattern without loading the UI."""
import argparse
import json
import math
from decimal import Decimal
from pathlib import Path

import sstim
from rdflib import Literal, Namespace, RDFS

EX = Namespace(sstim.TERM_NAMESPACE + "/exposure#")
S = Namespace(sstim.TERM_NAMESPACE + "#")


def favorite(data, index, base):
    choices = data.get("favorites", [data])
    if not 1 <= index <= len(choices):
        raise ValueError(f"Choose a favorite from 1 to {len(choices)}")
    signal = choices[index - 1]["signal"]

    def number(key):
        value = signal[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Expected a finite number for {key}")
        return Decimal(str(value))

    left, right = number("left_share"), number("right_share")
    level, duty = number("intensity"), number("duty")
    speed, duration = number("speed_hz"), number("duration_s")
    if not all(0 <= x <= 1 for x in (left, right, level, duty)):
        raise ValueError("Shares, intensity and duty must be fractions")
    if not math.isclose(float(left + right), 1.0) or min(speed, duration, level, duty) <= 0:
        raise ValueError("Check the motor balance, rate, duration, intensity and duty")

    spec = sstim.Stimulus(
        base, label="Selected rumble settings",
        description="Requested motor commands before pulse scheduling. Gains are normalized.",
    )
    rhythm = spec.signal(hz=float(speed), shape="envelope")
    gains = {"Left motor": level * left, "Right motor": level * right}
    for label in gains:
        spec.channel(
            label, signal=rhythm, seconds=float(duration), modality="tactile",
            medium="mechanical-vibration", placement="hands",
            parameter="vibration-intensity", mechanism="amplitude-modulation",
        )
    graph = spec.graph()
    for channel in graph.objects(None, S.hasStimulusChannel):
        name = str(graph.value(channel, RDFS.label, any=False))
        graph.add((channel, EX.hasGainLevel, Literal(gains[name])))
        graph.add((channel, EX.hasDutyCycle, Literal(duty)))
    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--index", type=int, default=1)
    parser.add_argument("--base", required=True)
    args = parser.parse_args()
    data = json.loads(args.record.read_text(encoding="utf-8"))
    graph = favorite(data, args.index, args.base)
    report = sstim.validate(graph, profile="full", version="0.22.0")
    if not report.ok:
        parser.error(str(report))
    with args.output.open("x", encoding="utf-8") as output:
        output.write(graph.serialize(format="turtle"))
