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
log_callback = print


def log(message):
    log_callback(message)


def talk(text, stop_event):
    log(f"Prog B: {text}")
    if stop_event.is_set():
        return

    async def say_to_file(path):
        communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
        await communicate.save(path)

    try:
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


def _speech_callback(command_queue, stop_event):
    def receive_audio(recognizer, audio):
        if stop_event.is_set():
            return
        try:
            command = recognizer.recognize_google(audio).strip().lower()
            if command and not stop_event.is_set():
                log(f"You said: {command}")
                command_queue.put(command)
        except sr.UnknownValueError:
            log("I couldn't understand that. Please try again.")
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


def _handle_command(command, command_queue, stop_event):
    if command in {"stop", "exit", "quit", "bye"}:
        talk("Goodbye!", stop_event)
        stop_event.set()
        return

    if "hello" in command or command == "hi":
        talk("Hi! How are you?", stop_event)
    elif "how are you" in command:
        talk("I'm just a program, but thanks for asking! How can I assist you today?", stop_event)
    elif "purpose" in command or "what can you do" in command:
        talk(
            "I'm Prog B, your personal assistant. I can answer simple questions, search the web, "
            "tell you the time and date, and tell jokes. Just speak or type a command.",
            stop_event,
        )
    elif "time" in command:
        current_time = datetime.datetime.now().strftime("%I:%M %p")
        talk(f"The current time is {current_time}.", stop_event)
    elif "date" in command:
        current_date = datetime.datetime.now().strftime("%Y-%m-%d")
        talk(f"Today's date is {current_date}.", stop_event)
    elif "open youtube" in command:
        _open_website("https://www.youtube.com")
        talk("Opening YouTube.", stop_event)
    elif "open google" in command:
        _open_website("https://www.google.com")
        talk("Opening Google.", stop_event)
    elif "open wikipedia" in command:
        _open_website("https://www.wikipedia.org")
        talk("Opening Wikipedia.", stop_event)
    elif "who made you" in command:
        talk("I was created by Pragyanam Mahat, who loves coding.", stop_event)
    elif "thank" in command:
        talk("You're welcome! If you need anything else, just let me know.", stop_event)
    elif command == "google" or command == "search":
        talk("What would you like to search for? Type or say your search.", stop_event)
        search_query = _next_command(command_queue, stop_event)
        if search_query:
            webbrowser.open(
                "https://www.google.com/search?q="
                + urllib.parse.quote_plus(search_query)
            )
            talk(f"Searching for {search_query}.", stop_event)
    elif command.startswith("google ") or command.startswith("search "):
        search_query = command.split(" ", 1)[1]
        webbrowser.open(
            "https://www.google.com/search?q=" + urllib.parse.quote_plus(search_query)
        )
    elif command.startswith("open "):
        address = command[5:].strip()
        if address:
            _open_website(address)
            talk(f"Opening {address}.", stop_event)
    elif command == "open":
        talk("Which website should I open? Type or say its address.", stop_event)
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
        talk("Opening a text editor.", stop_event)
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
        talk(pyjokes.get_joke(language="en", category="neutral"), stop_event)
    elif command:
        talk("Sorry, I didn't understand that command.", stop_event)


def run_progb(command_queue, stop_event):
    stop_listening = None
    try:
        try:
            mic = sr.Microphone()
            with mic as source:
                log("Calibrating microphone...")
                listener.adjust_for_ambient_noise(source, duration=1)
            if not stop_event.is_set():
                stop_listening = listener.listen_in_background(
                    mic, _speech_callback(command_queue, stop_event), phrase_time_limit=6
                )
                log("Listening for voice commands. You can also type below.")
        except (OSError, AttributeError) as error:
            log(f"Microphone unavailable; text commands are still enabled: {error}")
        except Exception as error:
            log(f"Could not start microphone listening; text commands are still enabled: {error}")

        if not stop_event.is_set():
            talk("Hello! I'm ready for your command.", stop_event)

        while not stop_event.is_set():
            try:
                command = command_queue.get(timeout=0.1).strip().lower()
            except queue.Empty:
                continue
            if command:
                _handle_command(command, command_queue, stop_event)
    finally:
        if stop_listening is not None:
            stop_listening(wait_for_stop=False)
        log("Assistant stopped.")


def stop_progb(stop_event):
    stop_event.set()
    try:
        if pygame.mixer.get_init() is not None:
            pygame.mixer.music.stop()
    except pygame.error as error:
        log(f"Could not stop audio playback: {error}")
