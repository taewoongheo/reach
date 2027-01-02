"""Cut the character out of the flat magenta background it is generated on."""

import tempfile
from itertools import batched
from pathlib import Path

from app.common.process import run_process
from app.tables import AssetKind

# How much the edge is smoothed. The edges of a compressed video are rougher than a picture's.
SMOOTHING: dict[AssetKind, float] = {"image": 1.2, "video": 4}
OUTPUT_TYPES: dict[AssetKind, str] = {"image": "image/png", "video": "video/webm"}
LUT_SIZE = 33

# A small square from each corner, side by side, scaled down to one pixel each.
FOUR_CORNERS = (
    "[0:v]split=4[a][b][c][d];"
    "[a]crop=16:16:6:6[a];[b]crop=16:16:iw-22:6[b];"
    "[c]crop=16:16:6:ih-22[c];[d]crop=16:16:iw-22:ih-22[d];"
    "[a][b][c][d]hstack=4,scale=4:1:flags=area,format=rgb24[out]"
)


class CuttingError(Exception):
    pass


async def remove_background(source: Path, kind: AssetKind, output: Path) -> None:
    """Write a copy of `source` that is see-through where the background was."""
    key = await find_background_colour(source)
    if kind == "image":
        encoding = ["-frames:v", "1", "-c:v", "png", "-f", "image2", "-update", "1"]
    else:
        encoding = [
            *("-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "20", "-b:v", "0"),
            # Many key frames, because the editor jumps around in the file.
            *("-row-mt", "1", "-cpu-used", "3", "-auto-alt-ref", "0", "-g", "15", "-f", "webm"),
        ]
    with tempfile.TemporaryDirectory(prefix="reach-cut-") as folder:
        write_despill_table(Path(folder) / "despill.cube")
        # The filter reads the table from the current folder, because a full path would need
        # characters that mean something else in a filter.
        await _ffmpeg(
            *("-i", source.resolve(), "-filter_complex", cut_out(key, SMOOTHING[kind])),
            *("-map", "[out]", *encoding, "-y", output.resolve()),
            cwd=Path(folder),
        )


def cut_out(key: str, smoothing: float) -> str:
    """Make a mask from the key colour, smooth its edge, and put it on the cleaned picture."""
    contrast = max(1, smoothing * 0.8)
    middle = 96 if smoothing > 2 else 128
    return ";".join(
        [
            "[0:v]format=rgba,split=2[color][keyed]",
            f"[keyed]colorkey=0x{key}:0.25:0.0,alphaextract[hard]",
            # Take one pixel off the edge, blur it, and make it steep again.
            f"[hard]erosion,gblur=sigma={smoothing},"
            f"lut=c0='clip((val-128)*{contrast:.2f}+{middle},0,255)'[mask]",
            "[color]lut3d=file=despill.cube[clean]",
            "[clean][mask]alphamerge[out]",
        ]
    )


async def find_background_colour(source: Path) -> str:
    """The background's real colour, such as "FE02FD". Each file is a little different.

    A body that is cut by the frame can cover some corners, so this looks at all four. In a close-up
    it covers all of them. Then there is next to nothing to cut away, and plain magenta will do.
    """
    with tempfile.TemporaryDirectory(prefix="reach-key-") as folder:
        corners = Path(folder) / "corners.rgb"
        await _ffmpeg(
            *("-i", source, "-filter_complex", FOUR_CORNERS, "-map", "[out]"),
            *("-frames:v", "1", "-f", "rawvideo", corners),
        )
        colours = [tuple(pixel) for pixel in batched(corners.read_bytes(), 3)]
    red, green, blue = max(colours, key=magenta)
    return f"{red:02X}{green:02X}{blue:02X}" if magenta((red, green, blue)) > 80 else "FF00FF"


def magenta(colour: tuple[int, int, int]) -> int:
    red, green, blue = colour
    return min(red, blue) - green


def write_despill_table(path: Path) -> None:
    """A colour table that takes the magenta light off the skin: red and blue above green go."""
    steps = [index / (LUT_SIZE - 1) for index in range(LUT_SIZE)]
    lines = [f"LUT_3D_SIZE {LUT_SIZE}"]
    for blue in steps:
        for green in steps:
            for red in steps:
                spill = max(0, min(red, blue) - green)
                lines.append(f"{red - spill:.5f} {green:.5f} {blue - spill:.5f}")
    path.write_text("\n".join(lines) + "\n")


async def _ffmpeg(*arguments: object, cwd: Path | None = None) -> None:
    command = ["ffmpeg", "-hide_banner", "-nostats", *map(str, arguments)]
    result = await run_process(command, timeout=600, cwd=cwd)
    if result.exit_code != 0:
        raise CuttingError(f"ffmpeg: {result.stderr[-500:]}")
