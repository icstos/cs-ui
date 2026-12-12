"""字体栈纯逻辑断言（不启窗口）。

字体这一层的价值全在"取不到也排得对"，所以这里测的是**链条**而不是文件名：

1. **首选是随包字体** —— 正文 / 等宽的首选族都来自 ``ui/data/fonts``，且文件
   真的在盘上（打包漏掉字体是最容易发生在发布环节的事）；
2. **系统字体退到回退链** —— 各平台原有的系统字体仍在链上（顺序：本平台正文 →
   中文屏显 → 通用族），且通用族恰好是最后一个；
3. **链不自我重复** —— 首选族不能出现在回退链里（否则 Flutter 会多查一次）；
4. **包内文件都能登记** —— ``font_sources`` 的两种形态（桌面绝对路径、Web 相对
   路径）都指向真实文件名，Web 相对路径落在 ``fonts/`` 子目录下；
5. **staging 幂等** —— 复制进临时 assets 目录后文件存在、大小对、重复调用不改内容；
6. **等宽单字宽** —— JetBrains Mono 是 0.6em，未知字体有默认值，名字空格/连字符
   不影响查表（0.5em 与 0.6em 的差别就是光标每行偏移 16%）。

真机上的字形观感交给截图探针，这里只管"链条是否成立"。

用法::

    python scripts/_fonts_logic.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.core import fonts

_passes = 0
_fails = 0


def check(name: str, got: object, want: object) -> None:
    global _fails, _passes
    if got == want:
        _passes += 1
        print(f"PASS  {name}")
    else:
        _fails += 1
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, ok: bool, detail: str = "") -> None:
    check(name + (f" ({detail})" if detail else ""), bool(ok), True)


PLATFORMS = ("windows", "macos", "ios", "android", "linux", "web")
#: 各平台"原来的首选字体"—— 现在必须在回退链里（这是本次改动的核心：
#: 首选换成随包字体，系统字体不丢，只是退位）。
OLD_BODY = {
    "windows": "Segoe UI",
    "macos": "Helvetica Neue",
    "ios": "Helvetica Neue",
    "android": "Roboto",
    "linux": "DejaVu Sans",
    "web": "system-ui",
}
OLD_MONO = {
    "windows": "Consolas",
    "macos": "Menlo",
    "ios": "Menlo",
    "android": "Droid Sans Mono",
    "linux": "DejaVu Sans Mono",
    "web": "Consolas",
}

print("=== 随包字体文件 ===")
check_true(
    "正文字体文件在盘上", fonts.BODY_FONT_FILE.exists(), str(fonts.BODY_FONT_FILE)
)
check_true(
    "等宽字体文件在盘上", fonts.MONO_FONT_FILE.exists(), str(fonts.MONO_FONT_FILE)
)
check(
    "正文字体是装的阿里巴巴普惠体",
    fonts.BODY_FONT_FILE.name,
    "AlibabaPuHuiTi-3-55-Regular.otf",
)
check(
    "等宽字体是 JetBrains Mono", fonts.MONO_FONT_FILE.name, "JetBrainsMono-Regular.otf"
)
check_true("正文 OTF 有实体内容", fonts.BODY_FONT_FILE.stat().st_size > 1_000_000)
check_true("等宽 TTF 有实体内容", fonts.MONO_FONT_FILE.stat().st_size > 100_000)
check(
    "族名取自文件内 family name",
    (fonts.BODY_FAMILY, fonts.MONO_FAMILY),
    ("Alibaba PuHuiTi 3.0", "JetBrains Mono"),
)

print()
print("=== 正文字体栈 ===")
for platform in PLATFORMS:
    cfg = fonts.get_body_font_config(platform)
    check(f"{platform} 首选随包字体", cfg["font_family"], fonts.BODY_FAMILY)
    check_true(
        f"{platform} 原系统字体仍在回退链",
        OLD_BODY[platform] in cfg["fallback"],
        OLD_BODY[platform],
    )
    check(f"{platform} 通用族收尾", cfg["fallback"][-1], "sans-serif")
    check_true(f"{platform} 首选不在回退链里", fonts.BODY_FAMILY not in cfg["fallback"])
    check_true(
        f"{platform} 回退链无重复", len(set(cfg["fallback"])) == len(cfg["fallback"])
    )
check(
    "未知平台也有兜底", fonts.get_body_font_config(None)["fallback"][-1], "sans-serif"
)
check(
    "未知平台首选仍是随包字体",
    fonts.get_body_font_config(None)["font_family"],
    fonts.BODY_FAMILY,
)
check(
    "未知平台带上三大平台代表字体",
    fonts.get_body_font_config("plan9")["fallback"][:3],
    ["Segoe UI", "Helvetica Neue", "Microsoft YaHei"],
)

print()
print("=== 等宽字体栈 ===")
for platform in PLATFORMS:
    cfg = fonts.get_monospace_font_config(platform)
    check(f"{platform} 首选随包等宽", cfg["font_family"], fonts.MONO_FAMILY)
    check_true(
        f"{platform} 原等宽字体仍在回退链",
        OLD_MONO[platform] in cfg["fallback"],
        OLD_MONO[platform],
    )
    check(f"{platform} 通用族收尾", cfg["fallback"][-1], "monospace")
    check_true(f"{platform} 首选不在回退链里", fonts.MONO_FAMILY not in cfg["fallback"])
    check_true(
        f"{platform} 回退链无重复", len(set(cfg["fallback"])) == len(cfg["fallback"])
    )
# JetBrains Mono 没有 CJK 字形，中文必须能落到系统屏显字体上，否则是方框。
check(
    "Windows 等宽链里中文有归处",
    "Microsoft YaHei" in fonts.get_monospace_font_config("windows")["fallback"],
    True,
)
check(
    "Linux 等宽链里中文有归处",
    "Noto Sans CJK SC" in fonts.get_monospace_font_config("linux")["fallback"],
    True,
)

print()
print("=== 平台记录后的一致视图 ===")
for platform in PLATFORMS:
    original = fonts._platform
    fonts._platform = platform
    try:
        check(
            f"{platform} monospace_family", fonts.monospace_family(), fonts.MONO_FAMILY
        )
        check(
            f"{platform} monospace_font_fallback 与配置同源",
            fonts.monospace_font_fallback(),
            fonts.get_monospace_font_config(platform)["fallback"],
        )
        check(
            f"{platform} body_font_fallback 与配置同源",
            fonts.body_font_fallback(),
            fonts.get_body_font_config(platform)["fallback"],
        )
    finally:
        fonts._platform = original

print()
print("=== 字体来源 ===")
desktop = fonts.font_sources(False)
check("桌面登记两个族", sorted(desktop), sorted([fonts.BODY_FAMILY, fonts.MONO_FAMILY]))
check_true("桌面用绝对路径", all(Path(src).is_absolute() for src in desktop.values()))
check_true("桌面路径指向真实文件", all(Path(src).exists() for src in desktop.values()))
web = fonts.font_sources(True)
check_true(
    "Web 用 assets 相对路径",
    all(src.startswith(f"{fonts.FONT_ASSETS_DIR}/") for src in web.values()),
)
check_true(
    "Web 路径是正斜杠", all("/" in src and "\\" not in src for src in web.values())
)
check(
    "Web 路径以文件名收尾",
    {Path(src).name for src in web.values()},
    {fonts.BODY_FONT_FILE.name, fonts.MONO_FONT_FILE.name},
)

print()
print("=== staging（幂等） ===")
with tempfile.TemporaryDirectory() as tmp:
    staged = fonts.stage_fonts(tmp)
    check(
        "两个字体都铺进去了",
        sorted(staged),
        sorted([fonts.BODY_FAMILY, fonts.MONO_FAMILY]),
    )
    for family, rel in staged.items():
        dest = Path(tmp) / rel
        check_true(f"{family} 落盘", dest.exists(), str(dest))
        source = (
            fonts.BODY_FONT_FILE
            if family == fonts.BODY_FAMILY
            else fonts.MONO_FONT_FILE
        )
        check(f"{family} 大小一致", dest.stat().st_size, source.stat().st_size)
    first_mtime = (Path(tmp) / staged[fonts.BODY_FAMILY]).stat().st_mtime_ns
    again = fonts.stage_fonts(tmp)
    check("重复调用返回同一张表", again, staged)
    check(
        "已存在且大小一致就不再复制",
        (Path(tmp) / staged[fonts.BODY_FAMILY]).stat().st_mtime_ns,
        first_mtime,
    )
    # 大小不一致（旧版本残留）时应当覆盖
    dest = Path(tmp) / staged[fonts.BODY_FAMILY]
    dest.write_bytes(b"stale")
    fonts.stage_fonts(tmp)
    check(
        "大小不符会重新复制", dest.stat().st_size, fonts.BODY_FONT_FILE.stat().st_size
    )

print()
print("=== 等宽单字宽 ===")
check("JetBrains Mono 是 0.6em", fonts.mono_advance_em(fonts.MONO_FAMILY), 0.6)
check("不认字体名大小写", fonts.mono_advance_em("jetbrains mono"), 0.6)
check("不认连字符", fonts.mono_advance_em("JetBrains-Mono"), 0.6)
check("Consolas 是 0.55em", fonts.mono_advance_em("Consolas"), 0.55)
check("未知字体给 0.6em", fonts.mono_advance_em("Some Coding Font"), 0.6)
check("None 走默认值", fonts.mono_advance_em(None), 0.6)

print()
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
