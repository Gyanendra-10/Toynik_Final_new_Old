#!/usr/bin/env python3
"""Second round of AR page fixes, applied on top of patch.py's output.

  1. Faster loading
     - the model no longer sits in <a-assets>, so the Start button does not wait
       for the whole model download (it loads while the camera starts)
     - <audio> moved out of <a-assets> (iOS never preloads audio without a tap,
       so A-Frame used to wait for its 3 s asset timeout)
     - meshopt decoder for the compressed models
     - the card's .mind file starts downloading while the start screen shows
  2. Buttons
     - start screen uses the "Let's Start!" image button
     - Animate / Audio / German Audio use the new .webp pill buttons, laid out
       two per row, centred, sized for the phone width
  3. Model appearance
     - no jump to a wrong spot: the model stays hidden until a few poses agree,
       then the smoothing starts from the settled pose
     - the model grows in with a small bounce instead of popping up

Usage:  python3 tools/ar-fix/patch2.py   (idempotent; skips pages already done)
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MARK = "<!-- toynik-ar-fix v2 -->"

CSS = """
    /* ---- toynik-ar-fix v2: buttons ---- */
    #startBtn {
      width: min(72vw, 300px); padding: 0; border: none; border-radius: 0;
      background: none; transition: transform 0.15s ease, opacity 0.2s ease;
    }
    #startBtn img { width: 100%; height: auto; display: block; filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.45)); }
    #startBtn:active { transform: scale(0.95); }
    #startBtn:disabled { opacity: 0.45; }

    /* Animate / Audio / German: pill buttons, same height, 2 per row, centred.
       --h is the visible pill height; the art fills ~57% of its image height. */
    .button-container {
      --h: min(46px, calc((94vw - 8px) / 8.5));
      bottom: calc(12px + env(safe-area-inset-bottom));
      width: calc(var(--h) * 8.5 + 8px);
      flex-wrap: wrap; justify-content: center; gap: 0 8px;
    }
    .button-container .ar-button {
      height: calc(var(--h) * 1.6);
      background-size: auto calc(var(--h) / 0.57); background-position: center;
      filter: drop-shadow(0 4px 6px rgba(0, 0, 0, 0.35));
    }
    .button-container #animateBtn { width: calc(var(--h) * 4.26); }
    .button-container #audioBtn   { width: calc(var(--h) * 4.24); }
    .button-container #germanBtn  { width: calc(var(--h) * 5.26); }
    .button-container .ar-button:active { transform: scale(0.94); }
    /* A-Frame's fullscreen/VR corner button is not used here */
    .a-enter-vr, .a-enter-ar { display: none !important; }
"""

REVEAL_JS = """
      // ---------- smoothing: the model follows the card's pose gently ----------
      // One Euro filter (adaptive): strong smoothing while the card is still (no
      // shake), light smoothing while it moves (no lag). Works on the direction
      // from the camera (what you see sideways) and on log-distance (depth), so
      // the settings behave the same at any card distance.
      // On detection the model stays hidden until a few poses agree (MindAR's
      // first poses are often off), then starts from that pose and grows in.
      if (!follower) return;
      const SIDE_MIN_HZ = 0.25, SIDE_BETA = 80;
      const DEPTH_MIN_HZ = 0.3, DEPTH_BETA = 5;
      const SETTLE_FRAMES = 3, SETTLE_MAX_MS = 600, SETTLE_ANGLE = 0.035, SETTLE_DEPTH = 0.05;
      const GROW_MS = 550;
      const alpha = (hz, dt) => 1 / (1 + 1 / (2 * Math.PI * hz * dt));
      const easeOutBack = (t) => { const c = 1.6; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
      function OneEuro(minHz, beta, n) {
        this.x = null; this.dx = new Array(n).fill(0);
        this.step = (v, dt) => {
          if (!this.x) { this.x = v.slice(); return 0; }
          const ad = alpha(1, dt);
          let speed = 0;
          for (let i = 0; i < n; i++) {
            this.dx[i] += ad * ((v[i] - this.x[i]) / dt - this.dx[i]);
            speed += this.dx[i] * this.dx[i];
          }
          const a = alpha(minHz + beta * Math.sqrt(speed), dt);
          for (let i = 0; i < n; i++) this.x[i] += a * (v[i] - this.x[i]);
          return a;
        };
      }
      let side, depth, last = 0;
      let settling = false, settleStart = 0, steady = 0, growStart = 0;
      const prevDir = new THREE.Vector3(), dir = new THREE.Vector3();
      let prevDepth = 0;
      const pos = new THREE.Vector3(), quat = new THREE.Quaternion(), scl = new THREE.Vector3();
      const baseScale = new THREE.Vector3();
      target.addEventListener('targetFound', () => {
        settling = true; settleStart = performance.now(); steady = 0; growStart = 0;
        follower.setAttribute('visible', false);
      });
      target.addEventListener('targetLost', () => { settling = false; growStart = 0; });
      (function follow(now) {
        now = now || performance.now();
        const dt = Math.min(0.1, Math.max(0.001, (now - last) / 1000));
        last = now;
        if (targetVisible) {
          const t = target.object3D;
          const f = follower.object3D;
          t.updateMatrixWorld(true);
          t.matrixWorld.decompose(pos, quat, scl);
          const d = pos.length() || 1;
          dir.copy(pos).divideScalar(d);
          if (settling) {
            // wait for the pose to hold still for a few frames
            const ok = prevDepth > 0 && dir.angleTo(prevDir) < SETTLE_ANGLE && Math.abs(d - prevDepth) / d < SETTLE_DEPTH;
            steady = ok ? steady + 1 : 0;
            prevDir.copy(dir); prevDepth = d;
            if (steady >= SETTLE_FRAMES || now - settleStart > SETTLE_MAX_MS) {
              settling = false;
              side = new OneEuro(SIDE_MIN_HZ, SIDE_BETA, 3);
              depth = new OneEuro(DEPTH_MIN_HZ, DEPTH_BETA, 1);
              f.quaternion.copy(quat); baseScale.copy(scl);
              growStart = now;
              follower.setAttribute('visible', true);
            }
          }
          if (!settling && side) {
            const a = side.step([dir.x, dir.y, dir.z], dt);
            depth.step([Math.log(d)], dt);
            if (a) { f.quaternion.slerp(quat, a); baseScale.lerp(scl, a); }
            f.position.set(side.x[0], side.x[1], side.x[2]).normalize().multiplyScalar(Math.exp(depth.x[0]));
            const g = growStart ? Math.min(1, (now - growStart) / GROW_MS) : 1;
            f.scale.copy(baseScale).multiplyScalar(Math.max(0.001, easeOutBack(g)));
          }
        } else {
          prevDepth = 0;
        }
        requestAnimationFrame(follow);
      })();
    });
  </script>"""


def patch(text, path):
    if MARK in text:
        return None
    out = text

    def sub1(pattern, repl, s, flags=0, count=1):
        new, n = re.subn(pattern, repl, s, count=count, flags=flags)
        if n < 1:
            raise ValueError(f"{path}: pattern not found: {pattern[:70]}")
        return new

    # ---- 1. loading ----
    # model straight on the entity (not an <a-asset-item>)
    m = re.search(r'\s*<a-asset-item id="model" src="([^"]+)"></a-asset-item>', out)
    if not m:
        raise ValueError(f"{path}: model asset not found")
    model_src = m.group(1)
    out = out.replace(m.group(0), "", 1)
    out = sub1(r'(<a-gltf-model\b[^>]*?\bsrc=)"#model"', r'\1"' + model_src + '"', out, re.S)
    # audio out of <a-assets>
    assets = re.search(r"<a-assets>(.*?)</a-assets>", out, re.S)
    audios = re.findall(r"\s*(?:<!--[^>]*-->\s*)?<audio\b[^>]*></audio>", assets.group(1))
    inner = assets.group(1)
    for a in audios:
        inner = inner.replace(a, "", 1)
    if inner.strip():
        out = out.replace(assets.group(0), "<a-assets>" + inner + "</a-assets>", 1)
    else:
        out = re.sub(r"\s*<a-assets>.*?</a-assets>", "", out, count=1, flags=re.S)
    audio_html = "\n  <!-- sounds (outside a-assets so the scene does not wait for them) -->\n  " + \
        "\n  ".join(a.strip() for a in audios) + "\n"
    out = sub1(r"(</a-scene>\n)", r"\1" + audio_html.replace("\\", "\\\\"), out)
    # meshopt decoder for compressed models
    out = sub1(r"<a-scene\b", '<a-scene\n    gltf-model="meshoptDecoderPath: ../../js/meshopt_decoder.js"', out)
    # preconnect to the library hosts
    out = sub1(r'(  <!-- A-Frame \+ MindAR -->\n|  <script src="https://aframe\.io)',
               '  <link rel="preconnect" href="https://aframe.io">\n'
               '  <link rel="preconnect" href="https://cdn.jsdelivr.net">\n' + r"\1", out)
    # start downloading the card file while the start screen shows
    mind = re.search(r"imageTargetSrc: ([^;]+);", out).group(1)
    out = sub1(r"(      let arStarted = false;\n)",
               "      fetch('" + mind + "').catch(() => {});   // warm the cache for MindAR\n" + r"\1", out)

    # ---- 2. buttons ----
    out = sub1(r'<button id="startBtn" type="button" disabled>Loading\.\.\.</button>',
               '<button id="startBtn" type="button" disabled aria-label="Let\'s Start">'
               '<img src="../../images/start.webp" alt="Let\'s Start"></button>', out)
    out = out.replace("Tap Start, then point your camera at", "Tap Let's Start, then point your camera at")
    out = sub1(r"        startBtn\.innerText = 'Starting\.\.\.';\n", "", out)
    out = sub1(r"        startBtn\.innerText = 'Try Again';\n", "", out)
    out = sub1(r"startBtn\.disabled = false; startBtn\.innerText = 'Start';", "startBtn.disabled = false;", out)
    out = out.replace("then tap Try Again", "then tap Let’s Start again")
    out = out.replace("Tap Try Again", "Tap Let’s Start to try again")
    out = re.sub(r"\.\./\.\./button/(animate|audio|german)\.png", r"../../button/\1.webp", out)
    out = sub1(r"(  </style>)", CSS.replace("\\", "\\\\") + r"\1", out)

    # ---- 3. reveal + no snapping ----
    out = sub1(r"        if \(follower\) \{ snap = true; follower\.setAttribute\('visible', true\); \}\n", "", out)
    out = sub1(r"\n      // ---------- smoothing: the model follows the card's pose gently ----------.*?</script>",
               REVEAL_JS.replace("\\", "\\\\"), out, re.S)

    out = sub1(r"(<body[^>]*>)", r"\1\n  " + MARK, out)
    return out


def main():
    pages = sorted(glob.glob(os.path.join(ROOT, "new/pages/*/*.html")))
    changed = skipped = 0
    for p in pages:
        with open(p, encoding="utf-8") as f:
            text = f.read()
        new = patch(text, os.path.relpath(p, ROOT))
        if new is None:
            skipped += 1
            continue
        if "--check" not in sys.argv:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(new)
        changed += 1
    print(f"patched {changed} page(s), {skipped} already done")


if __name__ == "__main__":
    main()
