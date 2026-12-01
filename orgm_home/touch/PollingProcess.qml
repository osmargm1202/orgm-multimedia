// SPDX-License-Identifier: GPL-3.0-or-later
import Quickshell.Io

Process {
    id: worker

    required property string action
    property bool pending: false
    signal received(string data)

    command: ["orgm-home-control", "poll", action]
    stdinEnabled: true

    function poll() {
        if (!running) {
            running = true;
        } else if (!pending) {
            pending = true;
            write("poll\n");
        }
    }

    onStarted: poll()
    onExited: pending = false
    stdout: SplitParser {
        onRead: data => {
            worker.pending = false;
            worker.received(data);
        }
    }
}
