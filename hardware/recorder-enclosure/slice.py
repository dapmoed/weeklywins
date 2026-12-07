"""Slice the three oriented STL parts without sending a job to a printer."""
import argparse
import json
import subprocess
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--app", type=Path, default=Path("/Applications/BambuStudio.app"))
parser.add_argument("--printer", choices=("A1", "P1S"), default="A1")
args = parser.parse_args()
out = args.directory.resolve()
profile_root = args.app / "Contents/Resources/profiles/BBL"
preset_dir = out / "bambu-presets"
preset_dir.mkdir(exist_ok=True)


def resolve_preset(kind, name):
    data = json.loads((profile_root / kind / f"{name}.json").read_text())
    parent = data.pop("inherits", "")
    resolved = resolve_preset(kind, parent) if parent else {}
    for template in data.pop("include", []):
        resolved.update(resolve_preset(kind, template))
    resolved.update(data)
    return resolved


def prepare(kind, name):
    config = resolve_preset(kind, name)
    if kind == "process":
        config["enable_support"] = "0"
    target = preset_dir / f"{kind}.json"
    target.write_text(json.dumps(config, indent=2) + "\n")
    return target


inputs = [out / name for name in ("base.stl", "shell.stl", "key.stl")]
printer = f"Bambu Lab {args.printer}"
machine = prepare("machine", f"{printer} 0.4 nozzle")
if args.printer == "P1S":
    process = prepare("process", "0.20mm Standard @BBL X1C")
    filament = prepare("filament", "Generic PLA")
else:
    process = prepare("process", "0.20mm Standard @BBL A1")
    filament = prepare("filament", "Generic PLA @BBL A1")
model_name = f"WeeklyWins-Recorder-{args.printer}.3mf"
with (out / "slicer.log").open("w") as log:
    subprocess.run([
        str(args.app / "Contents/MacOS/BambuStudio"),
        "--debug", "3", "--outputdir", str(out),
        "--load-settings", f"{machine};{process}",
        "--load-filaments", str(filament),
        "--orient", "0", "--arrange", "1", "--slice", "0",
        "--export-3mf", model_name, *(str(file) for file in inputs),
    ], cwd=out, stdout=log, stderr=subprocess.STDOUT, check=True)
result = json.loads((out / "result.json").read_text())
assert result["return_code"] == 0, result
plates = result["sliced_plates"]
assert len(plates) == 1 and not plates[0]["warning_message"], plates
assert {part["name"] for part in plates[0]["objects"]} == {"base.stl", "shell.stl", "key.stl"}
with zipfile.ZipFile(out / model_name) as project:
    assert project.testzip() is None
    config = json.loads(project.read("Metadata/project_settings.config"))
    assert config["printer_model"] == printer, config["printer_model"]
    assert config["nozzle_diameter"] == ["0.4"], config["nozzle_diameter"]
    assert config["printable_area"] == ["0x0", "256x0", "256x256", "0x256"], config["printable_area"]
    assert config["machine_start_gcode"].strip(), "Missing printer start sequence"
    assert config["enable_support"] == "0", config["enable_support"]
    assert abs(float(config["layer_height"]) - .2) < 1e-6
    gcode = project.read("Metadata/plate_1.gcode")
    assert b"; CHANGE_LAYER" in gcode or b";LAYER_CHANGE" in gcode
    (out / "plate-preview.png").write_bytes(project.read("Metadata/plate_1.png"))
report = {
    "printer": config["printer_model"],
    "nozzle_mm": float(config["nozzle_diameter"][0]),
    "material": config["filament_type"],
    "layer_mm": float(config["layer_height"]),
    "supports": False,
    "generated_gcode_bytes": len(gcode),
    "sliced_plate": plates[0],
}
(out / "slicing-validation.json").write_text(json.dumps(report, indent=2) + "\n")
print(f"Sliced {model_name}: {len(gcode):,} bytes of checked G-code")
