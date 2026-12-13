#!/usr/bin/env python3
"""Third round of AR page fixes: one sound at a time.

While the normal sound or the German sound is playing, both sound buttons are
disabled (faded) and come back when the sound ends. Pages without German audio
get the same lock on their single Audio button, so it cannot be restarted
mid-sound.

Usage:  python3 tools/ar-fix/patch3.py   (idempotent; skips pages already done)
"""
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MARK = "<!-- toynik-ar-fix v3: one sound at a time -->"

SCRIPT = MARK + """
  <script>
    document.addEventListener('DOMContentLoaded', () => {
      const pairs = [['#sound', '#audioBtn'], ['#soundGerman', '#germanBtn']]
        .map(([a, b]) => [document.querySelector(a), document.querySelector(b)])
        .filter(([a, b]) => a && b);
      const buttons = pairs.map((p) => p[1]);
      let playing = null;
      const lock = (on) => buttons.forEach((b) => { b.disabled = on; });
      pairs.forEach(([audio, btn]) => {
        const done = () => { if (playing === audio) { playing = null; lock(false); } };
        // capture phase: runs before the page's own click handler starts the sound
        btn.addEventListener('click', () => {
          playing = audio;
          lock(true);
          // if the browser refused to play, do not leave the buttons locked
          setTimeout(() => { if (playing === audio && audio.paused) done(); }, 1500);
        }, true);
        audio.addEventListener('ended', done);
        audio.addEventListener('pause', done);
        audio.addEventListener('error', done);
      });
    });
  </script>
"""


def main():
    changed = skipped = 0
    for p in sorted(glob.glob(os.path.join(ROOT, "new/pages/*/*.html"))):
        with open(p, encoding="utf-8") as f:
            text = f.read()
        if MARK in text:
            skipped += 1
            continue
        i = text.rindex("</body>")
        text = text[:i] + "  " + SCRIPT + text[i:]
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        changed += 1
    print(f"patched {changed} page(s), {skipped} already done")


if __name__ == "__main__":
    main()
