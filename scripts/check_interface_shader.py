#!/usr/bin/env python3
"""Runs the shader of the interface on the processor and compares it with the software renderer.

    blood build cabal_ui_bench.main --release --lto full -o build/cabal_ui_bench
    scripts/check_interface_shader.py build/cabal_ui_bench

The shader and `pkg/cabal_ui/src/draw.blood` calculate the same thing twice. This compiles the text of the shader
as C++, with the few types and functions of Metal that it uses, fills every quad like a GPU and mixes the colors
as the pipeline says. No GPU is used. It needs `clang++`.
"""

import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHADER = ROOT / "pkg/cabal_metal/src/interface_shader.blood"

# Only the overloads that Metal has: a call that mixes types is refused here as well.
BEFORE = r"""
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
#define vertex
#define fragment
#define device
#define constant
typedef uint32_t uint;
struct float4 {
    float x, y, z, w;
    float4() : x(0), y(0), z(0), w(0) {}
    explicit float4(float v) : x(v), y(v), z(v), w(v) {}
    float4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
    float& operator[](int k) { return k == 0 ? x : k == 1 ? y : k == 2 ? z : w; }
};
static float4 operator+(float4 a, float4 b) { return float4(a.x + b.x, a.y + b.y, a.z + b.z, a.w + b.w); }
static float4 operator*(float4 a, float b) { return float4(a.x * b, a.y * b, a.z * b, a.w * b); }
static float4 operator/(float4 a, float b) { return float4(a.x / b, a.y / b, a.z / b, a.w / b); }
#define PICK(T) \
    static T min(T a, T b) { return a < b ? a : b; } \
    static T max(T a, T b) { return a > b ? a : b; } \
    static T clamp(T v, T a, T b) { return min(max(v, a), b); }
PICK(int) PICK(uint) PICK(long) PICK(float)
using std::sqrt;
"""

AFTER = r"""
static std::vector<uint8_t> read_all(const char* path) {
    std::vector<uint8_t> out;
    FILE* f = fopen(path, "rb");
    if (!f) { return out; }
    uint8_t part[65536];
    for (size_t n; (n = fread(part, 1, sizeof part, f)) > 0;) { out.insert(out.end(), part, part + n); }
    fclose(f);
    return out;
}

// Width, height, words of shapes, letters and pictures; those; the picture before and after.
int main(int argc, char** argv) {
    std::vector<uint8_t> file = read_all(argv[1]);
    if (file.size() < 20) { printf("no words in it\n"); return 1; }
    const uint* head = (const uint*)file.data();
    const uint wide = head[0], high = head[1];
    const uint* shapes = head + 5;
    const uint* letters = shapes + head[2];
    const uint* pictures = letters + head[3];
    const uint8_t* before = (const uint8_t*)(pictures + head[4]);
    const size_t pixels = size_t(wide) * high * 4;
    if (before + pixels * 2 != file.data() + file.size()) { printf("the file has another length than it says\n"); return 1; }
    std::vector<uint8_t> out(before, before + pixels);
    const UiShape* rows = (const UiShape*)shapes;
    const uint count = uint(rows[0].right);
    for (uint i = 0; i < count; i++) {
        float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f;
        UiCorner c;
        for (uint v = 0; v < 6; v++) {
            c = interface_vertex(v, i, rows);
            float x = (c.at.x + 1.0f) * 0.5f * float(wide), y = (1.0f - c.at.y) * 0.5f * float(high);
            x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y);
        }
        for (int y = 0; y < int(high); y++) {
            if (y + 0.5f < y0 || y + 0.5f >= y1) { continue; }
            for (int x = 0; x < int(wide); x++) {
                if (x + 0.5f < x0 || x + 0.5f >= x1) { continue; }
                c.at = float4(x + 0.5f, y + 0.5f, 0.0f, 1.0f);
                float4 color = interface_fragment(c, rows, letters, pictures);
                uint8_t* to = &out[(size_t(y) * wide + x) * 4];
                for (int k = 0; k < 3; k++) {
                    float mixed = color[k] + to[k] / 255.0f * (1.0f - color.w);
                    to[k] = uint8_t(clamp(mixed, 0.0f, 1.0f) * 255.0f + 0.5f);
                }
            }
        }
    }
    const uint8_t* wanted = before + pixels;
    int most = 0;
    size_t changed = 0, other = 0;
    for (size_t i = 0; i < pixels; i++) {
        if (i % 4 == 3) { continue; }
        int d = std::abs(int(out[i]) - int(wanted[i]));
        changed += wanted[i] != before[i];
        other += d > 0;
        most = d > most ? d : most;
    }
    printf("%u shapes, %zu values drawn, %zu of them not equal, at most %d of 255 apart\n", count, changed, other, most);
    return most > atoi(argv[2]) || changed == 0;
}
"""

# The GPU mixes a border and what is within it in one step, the software in two: each may round once more.
ALLOWED = {"letters": 1, "menu": 1, "numbers": 1, "any": 2}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    text = re.search(r'"""\n(.*)"""', SHADER.read_text(), re.S)
    if not text:
        print(f"no shader found in {SHADER}")
        return 1
    with tempfile.TemporaryDirectory() as made:
        folder = pathlib.Path(made)
        (folder / "shader.cpp").write_text(BEFORE + text.group(1) + AFTER)
        subprocess.run(
            ["clang++", "-std=c++17", "-O2", "-fno-strict-aliasing", "-ffp-contract=off", "-Wno-unknown-attributes", "-Wno-ignored-attributes",
             "-fsanitize=undefined", "-fsanitize-trap=undefined", "-o", folder / "shader", folder / "shader.cpp"], check=True)
        subprocess.run([sys.argv[1], "shader", folder], check=True, stdout=subprocess.DEVNULL)
        failed = False
        for name, allowed in ALLOWED.items():
            r = subprocess.run([folder / "shader", folder / f"{name}.words", str(allowed)], capture_output=True, text=True)
            failed |= r.returncode != 0
            print(f"{'ok    ' if r.returncode == 0 else 'FAILED'}  {name}: {(r.stdout + r.stderr).strip()}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
