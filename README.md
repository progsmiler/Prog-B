# Prog B

Prog B is a voice assistant with a desktop interface. Run `gui.py` to start it.
Press **Start Prog B**, then speak a command or type one in the command field and
press **Send** (or Enter). The **Stop Prog B** button stops listening and audio
playback. Voice capture pauses while Prog B speaks to avoid hearing audio from
the computer's speakers. Speaker monitor/loopback inputs are skipped when
choosing a microphone. Typed commands remain available if no microphone is found.

Supported commands include:

- `hi`, `hello`, `how are you`, `purpose`, and `who made you`
- `time` and `date`
- `google cats` or `search cats`; `google` or `search` alone asks for a follow-up command
- `what is <question>`
- `open google`, `open youtube`, `open wikipedia`, or `open <website>`
- `notes` to open `ProgB-notes.txt` in the system's default text editor
- `joke`, `thank you`, and `stop`/`exit`/`quit`/`bye`

## Installation

Download and extract the release for Linux or Windows. To run from source, install
the project's Python dependencies and start `gui.py`.
