# Third-Party Notices — Liber Sonorum

Liber Sonorum ("ex nihilo") is distributed under the Creative Commons
Attribution-NonCommercial-ShareAlike 4.0 International Public License
(CC BY-NC-SA 4.0); see [LICENSE](LICENSE).

The third-party components listed below are **not** relicensed under CC BY-NC-SA 4.0.
They remain subject to their own copyright notices and licenses, reproduced or
referenced here as required by those licenses. The project's own source code,
documentation, and original artwork are separate from these components.

## Summary

| Component | Use | License | Copyright / holder |
| --- | --- | --- | --- |
| PySide6 (Qt for Python) | Runtime GUI | LGPL-3.0 or GPL-3.0 | The Qt Company Ltd. and contributors |
| librosa | Runtime audio analysis | ISC | librosa development team |
| soundfile | Runtime audio I/O | BSD-2-Clause | Bastian Bechtold and contributors |
| sounddevice | Runtime audio playback | MIT | Matthias Geier (formerly Florian Bruhin) |
| imageio-ffmpeg | Runtime FFmpeg binary wrapper | BSD-2-Clause | imageio contributors |
| FFmpeg (bundled binary) | Runtime decoding/encoding | LGPL-2.1+ or GPL-2.0+ (build-dependent) | The FFmpeg developers |
| NumPy | Runtime numerical arrays | BSD-3-Clause | NumPy Developers |
| SciPy | Runtime signal processing | BSD-3-Clause | Enthought, Inc. / SciPy Developers |
| platformdirs | Runtime platform paths | MIT | The platformdirs developers |
| CairoSVG | Build only (icon rendering) | LGPL-3.0 | Guillaume Ayoub and contributors |
| Pillow | Build only (PNG/ICO assembly) | HPND (MIT-CMU / PIL) | Secret Labs AB, Fredrik Lundh, Jeffrey "Alex" Clark, and Pillow contributors |
| UnifrakturMaguntia | Typographic inspiration for the hand-drawn blackletter L (font not bundled) | SIL OFL 1.1 | j. 'mach' wust; Peter Wiegel |

---

## Runtime dependencies

### PySide6 (Qt for Python)

- **Copyright:** Copyright (C) The Qt Company Ltd. and contributors.
- **License:** GNU Lesser General Public License, version 3 (LGPL-3.0), or
  GNU General Public License, version 3 (GPL-3.0); Qt for Python is dual-licensed.
  Individual Qt add-on modules may carry different terms — consult the Qt
  package's `LICENSE` files for the exact set of modules shipped.
- **Upstream:** <https://www.qt.io/qt-for-python>

When distributing an application that includes PySide6/Qt: preserve the Qt
copyright and license notices, include the full LGPL-3.0 or GPL-3.0 license
text, and (under LGPL-3.0) permit relinking with a modified version of the
Qt libraries. Full texts: <https://www.gnu.org/licenses/lgpl-3.0.txt>,
<https://www.gnu.org/licenses/gpl-3.0.txt>.

### librosa

- **Copyright:** Copyright (c) 2013--2026, librosa development team.
- **License:** ISC License.
- **Upstream:** <https://librosa.org/> · <https://github.com/librosa/librosa>
- **Notice:** See Appendix A.1 (ISC).

### soundfile

- **Copyright:** Copyright (c) 2013, Bastian Bechtold; and contributors.
- **License:** BSD 2-Clause License.
- **Upstream:** <https://github.com/bastibe/python-soundfile>
- **Notice:** See Appendix A.2 (BSD-2-Clause). Includes/libsndfile is licensed
  under LGPL-2.1-or-later; see the bundled libsndfile distribution for its notice.

### sounddevice

- **Copyright:** Copyright (c) 2015-2025 Matthias Geier (original author:
  Florian Bruhin).
- **License:** MIT License.
- **Upstream:** <https://python-sounddevice.readthedocs.io/> ·
  <https://github.com/spatialaudio/python-sounddevice>
- **Notice:** See Appendix A.4 (MIT).

### imageio-ffmpeg

- **Copyright:** Copyright (c) 2019-2025, imageio.
- **License:** BSD 2-Clause License (for the Python package).
- **Upstream:** <https://github.com/imageio/imageio-ffmpeg>
- **Notice:** See Appendix A.2 (BSD-2-Clause).

### FFmpeg (distributed via imageio-ffmpeg)

- **Copyright:** Copyright (c) 2000-2026 the FFmpeg developers.
- **License:** LGPL-2.1-or-later, or GPL-2.0-or-later, **depending on the build
  configuration** of the bundled `ffmpeg` executable. Statically linked builds
  that include GPL-licensed codecs (e.g. `libx264`) are GPL-licensed.
- **Upstream:** <https://ffmpeg.org/> · <https://git.ffmpeg.org/ffmpeg.git>
- **Notice:** Determine the exact license of the shipped binary with
  `ffmpeg -L` (or `imageio_ffmpeg.get_ffmpeg_exe() -L`) and include the
  corresponding license text and source-offer information when redistributing.
  Full texts: <https://www.gnu.org/licenses/old-licenses/lgpl-2.1.txt>,
  <https://www.gnu.org/licenses/old-licenses/gpl-2.0.txt>.

### NumPy

- **Copyright:** Copyright (c) 2005-2026, NumPy Developers.
- **License:** BSD 3-Clause License.
- **Upstream:** <https://numpy.org/> · <https://github.com/numpy/numpy>
- **Notice:** See Appendix A.3 (BSD-3-Clause).

### SciPy

- **Copyright:** Copyright (c) 2001-2002 Enthought, Inc.; 2003-, SciPy Developers.
- **License:** BSD 3-Clause License.
- **Upstream:** <https://scipy.org/> · <https://github.com/scipy/scipy>
- **Notice:** See Appendix A.3 (BSD-3-Clause). SciPy bundles third-party
  Fortran/C libraries with their own notices; see the SciPy distribution for
  details.

### platformdirs

- **Copyright:** Copyright (c) 2010-202x The platformdirs developers.
- **License:** MIT License.
- **Upstream:** <https://github.com/tox-dev/platformdirs>
- **Notice:** See Appendix A.4 (MIT).

---

## Build-only dependencies

These are used by `scripts/build_icon.py` to generate the application icon and
are not required at runtime by end users.

### CairoSVG

- **Copyright:** Copyright (c) Guillaume Ayoub and CairoSVG contributors.
- **License:** GNU Lesser General Public License, version 3 (LGPL-3.0).
- **Upstream:** <https://cairosvg.org/> · <https://github.com/Kozea/CairoSVG>
- **Notice:** Full text at <https://www.gnu.org/licenses/lgpl-3.0.txt>.
  CairoSVG relies on the system-installed Cairo graphics library (LGPL-2.1+),
  which is not bundled with Liber Sonorum.

### Pillow

- **Copyright:**
  - Copyright © 1997-2011 by Secret Labs AB
  - Copyright © 1995-2011 by Fredrik Lundh and contributors
  - Copyright © 2010 by Jeffrey 'Alex' Clark and contributors
  - Copyright © Pillow Contributors
- **License:** HPND — Historical Permission Notice and Disclaimer
  (the "MIT-CMU" / Python Imaging Library license; SPDX: HPND).
- **Upstream:** <https://python-pillow.org/> · <https://github.com/python-pillow/Pillow>
- **Notice:** See Appendix A.5 (HPND).

---

## Typographic acknowledgement

### UnifrakturMaguntia

- **Copyright:** Copyright (c) 2010, j. 'mach' wust, with Reserved Font Name
  UnifrakturMaguntia. Copyright (c) 2009, Peter Wiegel.
- **License:** SIL Open Font License, Version 1.1 (OFL-1.1).
- **Upstream:** <https://fonts.google.com/specimen/UnifrakturMaguntia> ·
  <https://github.com/google/fonts/tree/main/ofl/unifrakturmaguntia>

The blackletter `L` in `assets/icon.svg` is original hand-authored `<path>`
geometry inspired by historical Fraktur/textura capital letterforms, including
UnifrakturMaguntia. **No font file is bundled, embedded, or required to render
the icon.** This acknowledgement is provided as a courtesy and in case the
letterform is considered a derivative of the typeface's design; if so, the
font's Reserved Font Name must not be used for modified versions of the font
itself, and the SIL OFL 1.1 text applies to the font software, not to the SVG
artwork. Full OFL 1.1 text: <https://openfontlicense.org/open-font-license-official-text/>.

---

## Appendix A — Verbatim permission notices

### A.1 ISC License (librosa)

> Copyright (c) 2013--2026, librosa development team.
>
> Permission to use, copy, modify, and/or distribute this software for any
> purpose with or without fee is hereby granted, provided that the above
> copyright notice and this permission notice appear in all copies.
>
> THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
> WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
> MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
> ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
> WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
> ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
> OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

### A.2 BSD 2-Clause License (soundfile, imageio-ffmpeg)

> Redistribution and use in source and binary forms, with or without
> modification, are permitted provided that the following conditions are met:
>
> 1. Redistributions of source code must retain the above copyright notice,
>    this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice,
>    this list of conditions and the following disclaimer in the documentation
>    and/or other materials provided with the distribution.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
> AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
> IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
> ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
> LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
> CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
> SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
> INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
> CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
> ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
> POSSIBILITY OF SUCH DAMAGE.

### A.3 BSD 3-Clause License (NumPy, SciPy)

> Redistribution and use in source and binary forms, with or without
> modification, are permitted provided that the following conditions are met:
>
> 1. Redistributions of source code must retain the above copyright notice,
>    this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice,
>    this list of conditions and the following disclaimer in the documentation
>    and/or other materials provided with the distribution.
> 3. Neither the name of the copyright holder nor the names of its contributors
>    may be used to endorse or promote products derived from this software
>    without specific prior written permission.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
> AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
> IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
> ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
> LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
> CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
> SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
> INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
> CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
> ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
> POSSIBILITY OF SUCH DAMAGE.

### A.4 MIT License (sounddevice, platformdirs)

> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in
> all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
> THE SOFTWARE.

### A.5 HPND / MIT-CMU License (Pillow / PIL)

> The Python Imaging Library (PIL) is
>
>     Copyright © 1997-2011 by Secret Labs AB
>     Copyright © 1995-2011 by Fredrik Lundh and contributors
>
> Pillow is the friendly PIL fork. It is
>
>     Copyright © 2010 by Jeffrey 'Alex' Clark and contributors
>
> Like PIL, Pillow is licensed under the open source MIT-CMU License:
>
> By obtaining, using, and/or copying this software and/or its associated
> documentation, you agree that you have read, understood, and will comply
> with the following terms and conditions:
>
> Permission to use, copy, modify and distribute this software and its
> documentation for any purpose and without fee is hereby granted,
> provided that the above copyright notice appears in all copies, and that
> both that copyright notice and this permission notice appear in supporting
> documentation, and that the name of Secret Labs AB or the author not be
> used in advertising or publicity pertaining to distribution of the software
> without specific, written prior permission.
>
> SECRET LABS AB AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS
> SOFTWARE, INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS.
> IN NO EVENT SHALL SECRET LABS AB OR THE AUTHOR BE LIABLE FOR ANY SPECIAL,
> INDIRECT OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM
> LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE
> OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
> PERFORMANCE OF THIS SOFTWARE.
