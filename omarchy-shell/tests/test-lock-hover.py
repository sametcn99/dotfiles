#!/usr/bin/env python3
"""Exercise the patched black overlay offscreen without touching the live lock."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[2]
STOCK = Path(os.environ.get('OMARCHY_PATH', '/usr/share/omarchy')) / 'shell/plugins/lock'
RUNNER = shutil.which('qmltestrunner') or '/usr/lib/qt6/bin/qmltestrunner'

with tempfile.TemporaryDirectory(prefix='lock-hover-test-') as directory:
    work = Path(directory)
    for filename in ('Service.qml', 'LockView.qml'):
        shutil.copy2(STOCK / filename, work / filename)
    subprocess.run(['git', 'apply', str(REPO / 'omarchy-shell/lock-screen-hdmi.patch')], cwd=work, check=True)
    source = (work / 'LockView.qml').read_text()
    start = source.index('    Rectangle {\n      anchors.fill: parent\n      z: 1\n      color: "black"')
    end = source.index('\n    BorderSurface {', start)
    overlay = source[start:end]
    # Exercise the actual patched overlay, including Qt-generated hover events,
    # without constructing PAM/session-lock objects or changing real DPMS.
    qml = '''import QtQuick
import QtTest
Item {
  id: root
  width: 480; height: 320
  property bool screenBlanked: false
  property int wakes: 0
  property int focusRequests: 0
  signal wakeRequested()
  onWakeRequested: wakes += 1
  function forcePasswordFocus() { focusRequests += 1 }
  Rectangle { anchors.fill: parent; color: "grey" }
''' + overlay + '''
  TestCase {
    name: "LockBlackOverlay"
    when: windowShown
    function init() {
      root.screenBlanked = false
      mouseMove(root, 140, 100)
      wait(50)
      root.wakes = 0
      root.focusRequests = 0
    }
    function test_stationary_pointer_does_not_wake() {
      for (var i = 0; i < 3; ++i) {
        root.screenBlanked = true
        wait(100)
        compare(root.wakes, 0, "Overlay appearance must not wake a stationary pointer")
        root.screenBlanked = false
        wait(50)
      }
    }
    function test_hover_is_left_to_compositor_idle_monitor() {
      root.screenBlanked = true
      wait(50)
      mouseMove(root, 160, 120)
      wait(50)
      compare(root.wakes, 0, "QML hover must not be treated as physical activity")
    }
    function test_click_wakes_and_focuses_data() {
      return [ { tag: "left", button: Qt.LeftButton },
               { tag: "right", button: Qt.RightButton },
               { tag: "middle", button: Qt.MiddleButton } ]
    }
    function test_click_wakes_and_focuses(data) {
      root.screenBlanked = true
      wait(50)
      compare(root.wakes, 0)
      mouseClick(root, 140, 100, data.button)
      compare(root.wakes, 1)
      compare(root.focusRequests, 1)
    }
    function test_wheel_wakes_and_focuses() {
      root.screenBlanked = true
      wait(50)
      compare(root.wakes, 0)
      mouseWheel(root, 140, 100, 0, 120)
      compare(root.wakes, 1)
      compare(root.focusRequests, 1)
    }
  }
}
'''
    (work / 'tst_BlackOverlay.qml').write_text(qml)
    result = subprocess.run([RUNNER, '-input', str(work)], env={**os.environ,
        'QT_QPA_PLATFORM': 'offscreen', 'QT_QUICK_BACKEND': 'software',
        'QT_QPA_PLATFORMTHEME': ''}, timeout=20)
    raise SystemExit(result.returncode)
