import queue
import threading

import customtkinter as ctk

import progb


ctk.set_appearance_mode("dark")

app = ctk.CTk()
app.geometry("900x700")
app.title("Prog B")

textbox = ctk.CTkTextbox(app, width=840, height=530)
textbox.pack(padx=20, pady=(20, 10), fill="both", expand=True)

log_queue = queue.Queue()
command_queue = None
stop_event = None
assistant_thread = None


def gui_log(message):
    log_queue.put(message)


def display_logs():
    while True:
        try:
            message = log_queue.get_nowait()
        except queue.Empty:
            break
        textbox.insert("end", message + "\n")
        textbox.see("end")
    if stop_event is not None and stop_event.is_set():
        button.configure(text="Start Prog B")
    app.after(100, display_logs)


def send_command(event=None):
    command = command_entry.get().strip()
    if not command:
        return
    if command_queue is None or stop_event is None or stop_event.is_set():
        gui_log("Start Prog B before entering a command.")
    else:
        gui_log(f"You typed: {command}")
        command_queue.put(command)
    command_entry.delete(0, "end")


def toggle_assistant():
    global assistant_thread, command_queue, stop_event

    if stop_event is None or stop_event.is_set():
        command_queue = queue.Queue()
        stop_event = threading.Event()
        assistant_thread = threading.Thread(
            target=progb.run_progb,
            args=(command_queue, stop_event),
            daemon=True,
        )
        assistant_thread.start()
        button.configure(text="Stop Prog B")
    else:
        progb.stop_progb(stop_event)
        button.configure(text="Start Prog B")


def close_app():
    if stop_event is not None and not stop_event.is_set():
        progb.stop_progb(stop_event)
    app.destroy()


progb.log_callback = gui_log

command_row = ctk.CTkFrame(app)
command_row.pack(fill="x", padx=20, pady=(0, 10))

command_entry = ctk.CTkEntry(
    command_row,
    placeholder_text="Type a command (for example: time, google cats, or open example.com)",
)
command_entry.pack(side="left", fill="x", expand=True, padx=(10, 5), pady=10)
command_entry.bind("<Return>", send_command)

send_button = ctk.CTkButton(command_row, text="Send", width=90, command=send_command)
send_button.pack(side="left", padx=(5, 10), pady=10)

button = ctk.CTkButton(
    app,
    text="Start Prog B",
    width=200,
    command=toggle_assistant,
)
button.pack(pady=(0, 20))

app.protocol("WM_DELETE_WINDOW", close_app)
display_logs()
app.mainloop()
