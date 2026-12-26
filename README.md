# UncannyScript Mono

**A monospace ASCII typeface engineered for predictive error.**

UncannyScript Mono is an experimental display typeface that looks like a writing system but refuses to resolve into language. It keeps the rational surface of modern monospace typography — one 600-unit advance, uniform metrics, the full printable ASCII range — and contaminates that grid with nested oculi, hairline limbs, top-loaded bars and serrated "teeth." Two ordinary glyphs, `E` and `4`, are deliberately left intact.

The design target is the *linguistic uncanny valley*: fluent visual pattern on one side, an empty semantic channel on the other.

<p align="center">
  <a href="specimens/uncanny-script-specimen.png">
    <img src="specimens/uncanny-script-specimen.png" alt="UncannyScript Mono specimen sheet" width="100%">
  </a>
</p>

## ASCII replacement specimen

<p align="center">
  <a href="specimens/uncanny-script-ascii-replacement-specimen.png">
    <img src="specimens/uncanny-script-ascii-replacement-specimen.png" alt="UncannyScript Mono ASCII replacement specimen — glyph anatomy, full ASCII character set, hospital pathology report, emergency warning panel, and continuous writing sample" width="100%">
  </a>
</p>

A light-field companion to the sheet above: glyph anatomy and familiarity contamination, the complete printable ASCII set at 600 UPM, two official-interface context tests, and a continuous writing sample. Click to open the full-resolution sheet.

## The 15-second film

<a href="demo/uncannyscript-mono-15s-1080p.mp4">
  <img src="demo/uncannyscript-mono-preview.gif" alt="Animated preview of the UncannyScript Mono film" width="100%">
</a>

**Watch / download:** [UncannyScript Mono — 15-second film (1080p, stereo audio)](demo/uncannyscript-mono-15s-1080p.mp4)  
**Share frame:** [Poster still (1080p JPG)](demo/uncannyscript-mono-15s-1080p-poster.jpg)

- 1920 × 1080, 30 fps, 15.00 s, H.264 / AAC
- Six movements: cold open → title → glyph inventory → letter anatomy → familiar contamination → sign-off
- English-only on-screen typography, built for international release
- Background music: the first 15 seconds of **“Tethered to This World” by Infinity Frequencies**
- Distributed cut: the NTSC-treated scanline/analog pass (1.18 MB; final audio AAC 128 kbps)
- The renderer also retains its original procedural sound-design path for self-contained builds

The film's display typography is generated from the font in this repository; its interface labels use system label faces. The renderer in [`motion/`](motion/) produces the clean master and retains its procedural soundtrack synthesiser; the distributed MP4 above is the NTSC-treated cut.

## What makes it uncanny

The face keeps a strict **600/1000 UPM** monospace grid and a continuous Shirorekha-like top line. Weight is loaded above the reading line, so the glyphs hang from the rail instead of standing on the baseline. Inside that industrial, clinical skeleton are biological micro-forms: nested double-line ovals with abstract pupils, cilia-like limbs, dental serrations, knuckle-like folds, ganglion nodes and local loop structures such as `G` and `@`. The uppercase **E** and digit **4** are deliberately left as cold, standard geometric sans-serif forms.

| Device | How it appears | What it triggers |
| --- | --- | --- |
| **90% rational order** | 600-unit monospace cell, 1000 UPM, uniform cap and x-height, full ASCII punctuation | Recognition of "language" and an authoritative technical document |
| **Shirorekha-like top line** | Heavy, continuous bars at cap line; the forms hang from the rail | Inverted gravity; top-heavy reading pressure |
| **Nested oculi** | Concentric double-line ovals with abstract pupils inside letters and digits | Face-detection / eye-like pattern recognition |
| **Filiform limbs** | Hairline legs and cilia hanging from the baseline | Micro-organism, parasite and insect associations |
| **Dental serration & knuckle folds** | Small saw-tooth rows and segmented folds cut into select forms | Teeth, joints and body-like structures |
| **Ganglion nodes & local loops** | Thickened junctions, fine connectors, and self-contained loops such as `G` and `@` | Nerve/circuit associations and an impulse to read some glyphs inside-out |
| **Familiar contamination** | Standard **E** and **4** among 95 printable glyphs | The fear that a known system has been altered from within |

The body of the typeface is a modern monospace skeleton. The disruption is deliberately small in area and large in interpretation: the letter should be almost readable, never comfortably readable.

## At a glance

| Property | Value |
| --- | --- |
| Family | UncannyScript Mono |
| Style | Regular (single style) |
| Format | TrueType (`.ttf`) |
| File | [`fonts/UncannyScriptMono-Regular.ttf`](fonts/UncannyScriptMono-Regular.ttf) |
| File size | 24,180 bytes |
| SHA-256 | `362C2AD8641D4C7C81BD3ACDA7FE75F91590112A90217A0DD673F16A2B35D231` |
| Encoding | ASCII printable range U+0020–U+007E (95 glyphs, including space) |
| Vertical metrics | Ascender 840, descender −220, cap height 740, x-height 600 |
| Horizontal metrics | Every printable glyph advances 600 units; 1000 units per em |
| Structural signature | Continuous Shirorekha-like top line; weight concentrated above the reading line |
| OpenType layout | No `GSUB`, `GPOS` or `kern` tables — a plain, predictable monospace TrueType font |
| Embedding bits | `fsType = 0` (installable embedding flag set) |
| Foundry / version | Linguistic Uncanny Valley Foundry / Version 1.000 |

### Not yet in v1.000

The source design brief also discusses a bold cut, phonetic marks, the Chinese character **目**, and a spiral "reverse nesting" reading effect. None of those are present in this release. v1.000 is a single regular style covering printable ASCII only; the two "familiar contamination" glyphs are **E** and **4**. The film uses those two glyphs, not 目.

## Install

1. Download [`fonts/UncannyScriptMono-Regular.ttf`](fonts/UncannyScriptMono-Regular.ttf).
2. Install it:
   - **Windows:** double-click the file → *Install* (or right-click → *Install for all users*)
   - **macOS:** copy to `~/Library/Fonts/`
   - **Linux:** copy to `~/.local/share/fonts/` and run `fc-cache -f -v`
3. Select **UncannyScript Mono** in any application that can use a local TrueType font.
4. Type only basic ASCII. Replacement glyphs for out-of-range characters are not part of this release.

The film and both specimen sheets use the font as designed. For a quick look at the actual glyph set without installing anything, open the [specimen sheet](specimens/uncanny-script-specimen.png) or the [ASCII replacement specimen](specimens/uncanny-script-ascii-replacement-specimen.png).

### Try the sample effect

Install the TTF, then set an ordinary English paragraph, a hospital-report-style layout, or a system-error dialog in it. The contrast between a calm, official interface and the altered glyphs is the intended sample. The font is most effective when the content is legible enough to read as *a report* or *an error message* before the individual forms become wrong.

## Research and design notes

- [**The Linguistic Uncanny Valley — research brief, design rationale, and typeface notes**](docs/typeface-and-research.md) — the English adaptation of the source brief, with implementation checks and film documentation.
- [**Original Chinese source brief (archival)**](docs/source-brief.zh-CN.txt) — preserved as supplied, including its original OCR artifacts.

### How the argument works

The source brief is a design manifesto, not a formal literature review. It brings together four well-known perceptual and typographic ideas:

1. **Prediction error.** A highly ordered pattern can recruit the reading system before any meaningful word is available. The discomfort is in the gap between "this is language" and "I cannot decode it."
2. **Pareidolia.** Ovals, dots, fine appendages and serrated edges are easily misread as eyes, cells, parasites, teeth or circuitry. Repeated biological micro-structures keep the pattern ambiguous between writing and organism.
3. **Broken reading gravity.** Heavy top bars, low-hanging hairline limbs and occasional visually inverted glyph bodies disturb the expected spatial flow of a line.
4. **Mere-exposure and media anchoring.** Glitch text, medical forms, warning labels and machine error dialogs are familiar carriers of unfamiliar symbols. Placing the alien inside the visual language of modern administration makes it harder to dismiss as fantasy.

The brief's visual references are drawn from writing systems with strong loop density (Burmese, Sinhala, Thai), top-line or stacked construction (Devanagari, Tibetan), repeated rounded or serrated strokes (Georgian, Amharic, traditional Mongolian), and connected baselines with floating marks (Arabic, Syriac). They are *visual grammar references* for the design, not claims of direct derivation.

The complete English adaptation is in [docs/typeface-and-research.md](docs/typeface-and-research.md).

## Repository layout

```text
fonts/
  UncannyScriptMono-Regular.ttf
docs/
  typeface-and-research.md
  source-brief.zh-CN.txt
specimens/
  uncanny-script-specimen.png
  uncanny-script-ascii-replacement-specimen.png
demo/
  uncannyscript-mono-15s-1080p.mp4
  uncannyscript-mono-15s-1080p-poster.jpg
  uncannyscript-mono-preview.gif
motion/
  render_showcase.py
  requirements.txt
```

## Rebuild the film

Requirements: Python 3.11+, `ffmpeg` on `PATH`, and the Python dependencies below.

```bash
python -m pip install -r motion/requirements.txt
python motion/render_showcase.py --render   # 15 s film + original procedural soundtrack
python motion/render_showcase.py --render --music "/path/to/track.mp3"
                                            # 15 s film + first 15 s of an external track
python motion/render_showcase.py --poster   # regenerate the specimen sheet
python motion/render_showcase.py --stills   # review stills in motion/preview/
```

The clean master from the renderer uses the external music path: the first 15 seconds of the track are trimmed, loudness-normalised to −16 LUFS, given short fades, and muxed as AAC 256 kbps. The distributed MP4 is an NTSC-treated variant of the film (the same 15.00-second edit and soundtrack, with AAC 128 kbps in the final encode); the renderer below produces the clean master. The source music file is not stored separately in the repository. The clean render is deterministic for a given input soundtrack.

Label typography uses Cascadia Mono and Bahnschrift when available; set `DSH_LABEL_FONT` or `DSH_DISPLAY_FONT` to point at alternatives. The specimen typeface itself is always loaded from `fonts/UncannyScriptMono-Regular.ttf`.

## Using it responsibly

This is a display and conceptual typeface. Its intended use is specimen layouts, fiction, exhibition, and mock hospital-report or system-error visuals. Deliberate loss of legibility is the point; it is **not suitable** for real medical instructions, transit or safety signage, legal documents, navigation, or any context where a misread character could cause harm. Give it a caption, a story, or a controlled setting, and keep a plain secondary typeface wherever the information must be understood. The film treats the forms as a laboratory specimen rather than as functional signage.

## Credits

- Typeface, source brief and foundry identity: **Linguistic Uncanny Valley Foundry** / [silentwinter127-cv2](https://github.com/silentwinter127-cv2)
- Motion study: visuals and layout rendered procedurally from the font in [`motion/render_showcase.py`](motion/render_showcase.py)
- Background music: **“Tethered to This World” by Infinity Frequencies** (first 15 seconds, used as the film's soundtrack)

## License

No reuse or redistribution license has been declared for this repository yet. The font is published here for inspection and demonstration. If you intend to redistribute or modify it, please open an issue first. The background music is a separate work and remains the property of its creator.
