import asyncio
import datetime
import os
import platform
import queue
import subprocess
import tempfile
import threading
import urllib.parse
import webbrowser

import edge_tts
import pygame
import pyjokes
import speech_recognition as sr


listener = sr.Recognizer()
listener.dynamic_energy_threshold = True
listener.pause_threshold = 0.8
listener.non_speaking_duration = 0.5
log_callback = print


def log(message):
    log_callback(message)


def _is_loopback_device(name):
    name = name.casefold()
    return any(
        marker in name
        for marker in ("monitor", "loopback", "stereo mix", "what u hear", "wave out mix")
    )


def _is_generic_device(name):
    return name.strip().casefold() in {"default", "pulse", "pipewire", "sysdefault"}


def _select_microphone():
    pyaudio = sr.Microphone.get_pyaudio()
    audio = pyaudio.PyAudio()
    try:
        devices = []
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            if info.get("maxInputChannels", 0) > 0:
                devices.append((index, info.get("name", "")))

        try:
            default_index = int(audio.get_default_input_device_info()["index"])
        except (OSError, IOError, KeyError, TypeError, ValueError):
            default_index = None

        names = dict(devices)
        default_name = names.get(default_index, "")
        if default_name and not _is_loopback_device(default_name) and not _is_generic_device(default_name):
            selected_index = default_index
        else:
            microphones = [
                (index, name) for index, name in devices
                if not _is_loopback_device(name) and not _is_generic_device(name)
            ]
            if not microphones:
                if default_name and not _is_loopback_device(default_name):
                    selected_index = default_index
                else:
                    raise OSError(
                        "No microphone input found; speaker monitor/loopback devices are ignored."
                    )
            else:
                preferred = [
                    (index, name) for index, name in microphones
                    if any(word in name.casefold() for word in ("microphone", "mic", "headset"))
                ]
                selected_index = (preferred or microphones)[0][0]
        log(f"Using microphone: {names[selected_index]}")
        return sr.Microphone(device_index=selected_index)
    finally:
        audio.terminate()


class _MicrophoneSession:
    def __init__(self, recognizer, microphone, command_queue, stop_event):
        self.recognizer = recognizer
        self.microphone = microphone
        self.command_queue = command_queue
        self.stop_event = stop_event
        self._stop_listening = None

    def resume(self):
        if self.stop_event.is_set() or self._stop_listening is not None:
            return
        self._stop_listening = self.recognizer.listen_in_background(
            self.microphone,
            _speech_callback(self.command_queue, self.stop_event),
            phrase_time_limit=6,
        )

    def pause(self):
        stop_listening = self._stop_listening
        self._stop_listening = None
        if stop_listening is not None:
            stop_listening(wait_for_stop=True)

    def close(self):
        self.pause()


def talk(text, stop_event, microphone_session=None):
    if stop_event.is_set():
        return

    async def say_to_file(path):
        communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
        await communicate.save(path)

    try:
        if microphone_session is not None:
            microphone_session.pause()
        log(f"Prog B: {text}")
        with tempfile.TemporaryDirectory(prefix="progb-") as temp_dir:
            audio_path = os.path.join(temp_dir, "speech.mp3")
            asyncio.run(say_to_file(audio_path))
            if stop_event.is_set():
                return

            if pygame.mixer.get_init() is None:
                pygame.mixer.init()
            pygame.mixer.music.load(audio_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy() and not stop_event.wait(0.1):
                pass
            if stop_event.is_set():
                pygame.mixer.music.stop()
    except Exception as error:
        if not stop_event.is_set():
            log(f"Speech output error: {error}")
    finally:
        if microphone_session is not None:
            try:
                microphone_session.resume()
            except Exception as error:
                log(f"Could not resume microphone listening: {error}")


def _speech_callback(command_queue, stop_event):
    def receive_audio(recognizer, audio):
        if stop_event.is_set():
            return
        try:
            command = recognizer.recognize_google(audio, language="en-US").strip().lower()
            if command and not stop_event.is_set():
                log(f"You said: {command}")
                command_queue.put(command)
        except sr.UnknownValueError:
            if not stop_event.is_set():
                log("Speech was unclear; try speaking closer to the microphone.")
        except sr.RequestError as error:
            log(f"Speech recognition service error: {error}")

    return receive_audio


def _next_command(command_queue, stop_event):
    while not stop_event.is_set():
        try:
            return command_queue.get(timeout=0.1).strip().lower()
        except queue.Empty:
            continue
    return ""


def _open_website(address):
    address = address.strip()
    if not address:
        return
    if "://" not in address:
        address = "https://" + address
    webbrowser.open(address)


def _handle_command(command, command_queue, stop_event, microphone_session):
    first_word = command.partition(" ")[0]
    if command in {"stop", "exit", "quit", "bye"}:
        talk("Goodbye!", stop_event, microphone_session)
        stop_event.set()
        return

    if first_word in {"hi", "hey", "hello"}:
        talk("Hi! How are you?", stop_event, microphone_session)
    elif "how are you" in command:
        talk("I'm just a program, but thanks for asking! How can I assist you today?", stop_event, microphone_session)
    elif "purpose" in command or "what can you do" in command:
        talk(
            "I'm Prog B, your personal assistant. I can answer simple questions, search the web, "
            "tell you the time and date, and tell jokes. Just speak or type a command.",
            stop_event,
            microphone_session,
        )
    elif "time" in command:
        current_time = datetime.datetime.now().strftime("%I:%M %p")
        talk(f"The current time is {current_time}.", stop_event, microphone_session)
    elif "date" in command:
        current_date = datetime.datetime.now().strftime("%Y-%m-%d")
        talk(f"Today's date is {current_date}.", stop_event, microphone_session)
    elif "open youtube" in command:
        _open_website("https://www.youtube.com")
        talk("Opening YouTube.", stop_event, microphone_session)
    elif "open google" in command:
        _open_website("https://www.google.com")
        talk("Opening Google.", stop_event, microphone_session)
    elif "open wikipedia" in command:
        _open_website("https://www.wikipedia.org")
        talk("Opening Wikipedia.", stop_event, microphone_session)
    elif "who made you" in command:
        talk("I was created by Pragyanam Mahat, who loves coding.", stop_event, microphone_session)
    elif "thank" in command:
        talk("You're welcome! If you need anything else, just let me know.", stop_event, microphone_session)
    elif command == "google" or command == "search":
        talk("What would you like to search for? Type or say your search.", stop_event, microphone_session)
        search_query = _next_command(command_queue, stop_event)
        if search_query:
            webbrowser.open(
                "https://www.google.com/search?q="
                + urllib.parse.quote_plus(search_query)
            )
            talk(f"Searching for {search_query}.", stop_event, microphone_session)
    elif command.startswith("google ") or command.startswith("search "):
        search_query = command.split(" ", 1)[1]
        webbrowser.open(
            "https://www.google.com/search?q=" + urllib.parse.quote_plus(search_query)
        )
    elif command.startswith("open "):
        address = command[5:].strip()
        if address:
            _open_website(address)
            talk(f"Opening {address}.", stop_event, microphone_session)
    elif command == "open":
        talk("Which website should I open? Type or say its address.", stop_event, microphone_session)
        address = _next_command(command_queue, stop_event)
        if address:
            _open_website(address)
    elif command.startswith("what is "):
        question = command[8:].strip()
        if question:
            webbrowser.open(
                "https://www.google.com/search?q=" + urllib.parse.quote_plus(command)
            )
    elif command == "notes":
        talk("Opening a text editor.", stop_event, microphone_session)
        try:
            notes_path = os.path.join(os.path.expanduser("~"), "ProgB-notes.txt")
            open(notes_path, "a", encoding="utf-8").close()
            if platform.system() == "Windows":
                os.startfile(notes_path)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", "-e", notes_path])
            else:
                subprocess.Popen(["xdg-open", notes_path])
        except OSError as error:
            log(f"Could not open a text editor: {error}")
    elif "joke" in command or "make me laugh" in command:
        talk(pyjokes.get_joke(language="en", category="neutral"), stop_event, microphone_session)
    elif command:
        talk("Sorry, I didn't understand that command.", stop_event, microphone_session)


def run_progb(command_queue, stop_event):
    microphone_session = None
    try:
        if not stop_event.is_set():
            talk("Hello! I'm ready for your command.", stop_event)
        try:
            mic = _select_microphone()
            with mic as source:
                log("Calibrating microphone...")
                listener.adjust_for_ambient_noise(source, duration=1)
            if not stop_event.is_set():
                microphone_session = _MicrophoneSession(
                    listener, mic, command_queue, stop_event
                )
                microphone_session.resume()
                log("Listening for voice commands. You can also type below.")
        except (OSError, AttributeError) as error:
            log(f"Microphone unavailable; text commands are still enabled: {error}")
        except Exception as error:
            log(f"Could not start microphone listening; text commands are still enabled: {error}")

        while not stop_event.is_set():
            try:
                command = command_queue.get(timeout=0.1).strip().lower()
            except queue.Empty:
                continue
            if command:
                _handle_command(
                    command, command_queue, stop_event, microphone_session
                )
    finally:
        if microphone_session is not None:
            microphone_session.close()
        log("Assistant stopped.")


def stop_progb(stop_event):
    stop_event.set()
    try:
        if pygame.mixer.get_init() is not None:
            pygame.mixer.music.stop()
    except pygame.error as error:
        log(f"Could not stop audio playback: {error}")
