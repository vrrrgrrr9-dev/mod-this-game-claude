"""Stage the fighters' original effects as signed 16-bit mono PCM at 44.1 kHz."""

from pathlib import Path
import subprocess


EFFECT_PREFIXES = ("jeff_", "scyther_", "grey_", "emerald_")
SAMPLE_RATE = 44100


def stage_effects(assets, output, shipped=None, replacements=None):
    """Decode the shipped effects when rebuilding, or the rendered art for a fresh build."""
    assets, output = Path(assets), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    sources = {f"assets/{path.name}": path.read_bytes for path in assets.glob("*.ogg")
               if path.name.startswith(EFFECT_PREFIXES)}
    if shipped is not None:
        for name in shipped.namelist():
            if name.startswith(tuple(f"assets/{prefix}" for prefix in EFFECT_PREFIXES)) and name.endswith(".ogg"):
                sources[name] = lambda name=name: shipped.read(name)
    for name, path in (replacements or {}).items():
        if name in sources:
            sources[name] = Path(path).read_bytes

    clips = {}
    for name, read_source in sorted(sources.items()):
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "ogg", "-i", "pipe:0",
             "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE),
             "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"],
            input=read_source(), capture_output=True,
        )
        if result.returncode or len(result.stdout) < 2 or len(result.stdout) % 2:
            raise ValueError(f"Could not decode {name}: {result.stderr.decode(errors='replace').strip()}")
        path = output / Path(name).with_suffix(".pcm").name
        path.write_bytes(result.stdout)
        clips[f"assets/{path.name}"] = str(path)
    print(f"Prepared {len(clips)} in-memory sound effects")
    return clips
