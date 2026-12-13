#!/usr/bin/env python3
"""Fourth round of fixes: keep every button on screen, whatever the phone size.

AR pages: the back button and the Animate / Audio / German buttons are pinned
to the visible screen, sized from the real visible width AND height (phone
browser toolbars included), and lifted if they would still fall off the
bottom. The start screen scrolls instead of cutting off on short screens.

Menu pages: the list box is capped to the screen height so the whole card
(title + list) always fits; the list scrolls inside it.

Usage:  python3 tools/ar-fix/patch4.py   (idempotent; skips pages already done)
"""
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MARK = "<!-- toynik-ar-fix v4: keep buttons on screen -->"

AR_CSS = """
    /* ---- toynik-ar-fix v4: keep buttons on screen ---- */
    .back-button, .button-container { position: fixed; }
    .button-container { max-width: calc(100vw - 16px); }
    #startOverlay { overflow-y: auto; justify-content: safe center; }
  </style>"""

AR_SCRIPT = MARK + """
  <script>
    (function () {
      const vv = window.visualViewport;
      const box = document.querySelector('.button-container');
      const back = document.querySelector('.back-button');
      if (!box) return;
      function fit() {
        const W = vv ? vv.width : innerWidth;
        const H = vv ? vv.height : innerHeight;
        // pill height: fits the width (two per row) and uses at most ~30% of the height
        const h = Math.max(22, Math.min(46, (0.94 * W - 8) / 8.5, (0.30 * H) / 3.2));
        box.style.setProperty('--h', h.toFixed(1) + 'px');
        box.style.bottom = '';
        if (back) back.style.top = '';
        if (box.style.display === 'none') return;
        const r = box.getBoundingClientRect();
        const over = r.bottom - (H - 6);
        if (over > 0) box.style.bottom = (parseFloat(getComputedStyle(box).bottom) + over) + 'px';
        if (back) {
          const b = back.getBoundingClientRect();
          if (b.top < 4) back.style.top = '8px';
        }
      }
      new MutationObserver(fit).observe(box, { attributes: true, attributeFilter: ['style'] });
      addEventListener('resize', fit);
      addEventListener('orientationchange', () => setTimeout(fit, 300));
      if (vv) vv.addEventListener('resize', fit);
      fit();
    })();
  </script>
"""

MENU_CSS = """
        /* toynik-ar-fix v4: the whole menu card always fits the screen */
        #menu-container { max-height: min(24rem, calc(100vh - 150px)); max-height: min(24rem, calc(100dvh - 150px)); min-height: 140px; }
    </style>"""


def patch_ar(path):
    s = open(path, encoding="utf-8").read()
    if MARK in s:
        return False
    i = s.find("</style>")
    s = s[:i].rstrip() + "\n" + AR_CSS.lstrip("\n") + s[i + len("</style>"):]
    j = s.rfind("</body>")
    s = s[:j] + AR_SCRIPT + s[j:]
    open(path, "w", encoding="utf-8").write(s)
    return True


def patch_menu(path):
    s = open(path, encoding="utf-8").read()
    if "toynik-ar-fix v4" in s or 'id="menu-container"' not in s:
        return False
    i = s.find("</style>")
    s = s[:i].rstrip() + "\n" + MENU_CSS.lstrip("\n") + s[i + len("</style>"):]
    open(path, "w", encoding="utf-8").write(s)
    return True


ar = sum(patch_ar(p) for p in sorted(glob.glob(os.path.join(ROOT, "new/pages/*/*.html"))))
menu = sum(patch_menu(p) for p in sorted(glob.glob(os.path.join(ROOT, "new/pages/*.html"))))
print(f"patched {ar} AR page(s), {menu} menu page(s)")
