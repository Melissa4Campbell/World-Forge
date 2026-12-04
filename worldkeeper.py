import json
import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox

import zmq

# Each microservice runs in its own window. Worldkeeper only sends it messages through these ports.
SEARCH_PORT = 5561
NAME_PORT = 5575
REMINDER_PORT = 5576
EXPORT_PORT = 5577

# The save file lives in the same folder as this program, so it is always found.
FOLDER = os.path.dirname(os.path.abspath(__file__))
SAVE_FILE = os.path.join(FOLDER, "worldkeeper_data.json")
DAMAGED_FILE = os.path.join(FOLDER, "worldkeeper_data_damaged.json")

# The list of characters lives here. Each character is a small record with a name and a description.
characters = []

window = tk.Tk()
window.title("Worldkeeper")
window.geometry("720x620")
window.minsize(720, 620)

# The menu bar sits at the top of every screen.
menu_bar = tk.Frame(window, bg="#e8e8e8")
menu_bar.pack(fill="x")

# The status bar sits at the bottom of every screen and shows the save status and character count.
status_bar = tk.Label(window, text="", anchor="w", bg="#e8e8e8")
status_bar.pack(side="bottom", fill="x")

# The area between the two bars where screens get swapped in and out.
content = tk.Frame(window)
content.pack(fill="both", expand=True)


def update_status(saved):
    # Updates the bar at the bottom with the save status and the number of characters.
    state = "All changes saved" if saved else "Unsaved changes"
    count = len(characters)
    word = "character" if count == 1 else "characters"
    status_bar.config(text=state + "     " + str(count) + " " + word)


def save_characters():
    # Writes every character to the save file on this computer.
    with open(SAVE_FILE, "w", encoding="utf8") as file:
        json.dump(characters, file, indent=2, ensure_ascii=False)
    update_status(True)


def handle_key(event):
    # Saves the characters when Ctrl+S is pressed. Windows reports the Control key as the number 4.
    if event.state & 4 and event.keysym.lower() == "s":
        save_characters()


def send_request(port, request, wait):
    # Sends one JSON request to a microservice and waits for the reply. Returns None if nothing answers.
    socket = zmq.Context.instance().socket(zmq.REQ)
    socket.setsockopt(zmq.RCVTIMEO, wait)
    socket.setsockopt(zmq.LINGER, 0)
    try:
        socket.connect("tcp://127.0.0.1:" + str(port))
        socket.send_string(json.dumps(request))
        return json.loads(socket.recv_string())
    except zmq.Again:
        return None
    finally:
        socket.close()


def show_traffic(service, port, request, reply):
    # Prints the request and the reply in the PowerShell window.
    print()
    print("REQUEST to " + service + " on port " + str(port) + ": " + json.dumps(request))
    print("REPLY from " + service + ": " + json.dumps(reply), flush=True)


def ask_service(service, port, request):
    # Asks a microservice for something and tells the writer if it did not work.
    reply = send_request(port, request, 3000)
    show_traffic(service, port, request, reply)
    if reply is None:
        messagebox.showinfo("No answer", "The " + service + " did not answer. Start it, then try again.")
        return None
    if reply["status"] != "ok":
        messagebox.showinfo(service, reply["message"])
        return None
    return reply


def search_characters(term):
    # Asks the Search/Filter microservice for the characters that contain the search word.
    term = term.strip()
    if term == "":
        show_character_list()
        return
    request = {"action": "search", "term": term, "records": characters}
    reply = ask_service("Search/Filter service", SEARCH_PORT, request)
    if reply is not None:
        show_character_list(reply["results"], term)


def suggest_names(name_box, suggestions):
    # Asks the Name Generator microservice for five names. Clicking one puts it in the name box.
    request = {"type": "character", "count": 5}
    reply = ask_service("Name Generator", NAME_PORT, request)
    if reply is None:
        return
    for widget in suggestions.winfo_children():
        widget.destroy()
    tk.Label(suggestions, text="Click one:").pack(side="left")
    for name in reply["names"]:
        def use_name(chosen=name):
            name_box.delete(0, "end")
            name_box.insert(0, chosen)
        tk.Button(suggestions, text=name, command=use_name).pack(side="left", padx=3)


def set_reminder(character, wait, result_label):
    # Asks the Reminder microservice to save a reminder about this character.
    due = (datetime.now() + wait).isoformat(timespec="seconds")
    request = {"action": "create", "message": "Time to work on " + character["name"] + "!", "due": due}
    reply = ask_service("Reminder service", REMINDER_PORT, request)
    if reply is not None:
        result_label.config(text="Reminder number " + str(reply["reminder_id"]) + " is saved.")


def check_reminders():
    # Every 5 seconds, asks the Reminder microservice if any reminder is due.
    request = {"action": "due"}
    reply = send_request(REMINDER_PORT, request, 500)
    if reply is not None and reply["status"] == "ok" and reply["reminders"]:
        show_traffic("Reminder service", REMINDER_PORT, request, reply)
        messages = [reminder["message"] for reminder in reply["reminders"]]
        messagebox.showinfo("Reminder", "\n".join(messages))
    window.after(5000, check_reminders)


def export_characters(file_format):
    # Asks the Data Export microservice to save the characters as a CSV or text file.
    if len(characters) == 0:
        messagebox.showinfo("Nothing to export", "Add a character first, then export.")
        return
    request = {"format": file_format, "file_name": "my_characters", "records": characters}
    reply = ask_service("Data Export service", EXPORT_PORT, request)
    if reply is not None:
        messagebox.showinfo("Export finished", "Your characters were saved to:\n" + reply["file_path"])


def is_valid(data):
    # Checks that loaded data is a list of characters that each have a name and a description.
    if not isinstance(data, list):
        return False
    for item in data:
        if not isinstance(item, dict) or "name" not in item or "description" not in item:
            return False
    return True


def handle_damaged_file():
    # Keeps a copy of the damaged file and tells the writer, so the program opens empty instead of crashing.
    os.replace(SAVE_FILE, DAMAGED_FILE)
    messagebox.showinfo(
        "Your save file could not be read",
        "Worldkeeper could not open worldkeeper_data.json, so it started with an empty list. "
        "A copy of the damaged file was kept as worldkeeper_data_damaged.json.")


def load_characters():
    # Loads saved characters when the program opens. If there is no file, the list stays empty.
    if not os.path.exists(SAVE_FILE):
        return
    try:
        with open(SAVE_FILE, "r", encoding="utf8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        data = None
    if is_valid(data):
        characters.extend(data)
    else:
        handle_damaged_file()


def clear_screen():
    # Removes everything from the content area so a new screen can be shown.
    for widget in content.winfo_children():
        widget.destroy()


def add_info_box(parent, heading, lines, wrap):
    # Builds one box with a bold heading and a few lines of text underneath.
    box = tk.LabelFrame(parent, text=heading, font=("Arial", 11, "bold"), padx=10, pady=5)
    box.pack(side="left", fill="both", expand=True, padx=5, pady=5)
    for line in lines:
        tk.Label(box, text=line, wraplength=wrap, justify="left", anchor="w").pack(anchor="w", pady=2)


def show_welcome():
    # Shows the Welcome screen (screen 1). It explains the benefits, the costs, and the steps.
    clear_screen()
    tk.Label(content, text="Welcome to Worldkeeper", font=("Arial", 20)).pack(pady=(20, 0))
    tk.Label(content, text="A notebook for the people in your fantasy world.").pack(pady=(0, 10))
    boxes = tk.Frame(content)
    boxes.pack(fill="x", padx=15)
    add_info_box(boxes, "What it does for you", [
        "Keeps every character's name and description in one place.",
        "Lets you find any detail in seconds instead of digging through scattered notes.",
        "Gives you more time to write."], 290)
    add_info_box(boxes, "What it costs you", [
        "Nothing. It is free and needs no account.",
        "Characters are saved only in a file on this computer. Nothing is uploaded.",
        "Adding your first character takes about 2 minutes."], 290)
    steps = tk.Frame(content)
    steps.pack(fill="x", padx=15)
    add_info_box(steps, "How it works", [
        "Step 1: Click Add Character, then type a name and a description.",
        "Step 2: Check your list. Click a name to read its description.",
        "Step 3: Click Save so your characters are here next time."], 640)
    tk.Button(content, text="Go to My Characters", command=show_character_list).pack(pady=10)
    tk.Label(content, text="Already know your way around? Click Characters in the menu above to skip this page.").pack()


def show_names(shown):
    # Shows the name of each character in the list given. Clicking a name opens its details.
    tk.Label(content, text="Click a name to see its description.").pack(anchor="w", padx=40, pady=5)
    for character in shown:
        tk.Button(content, text=character["name"], font=("Arial", 13), relief="flat", anchor="w",
                  fg="#1a4fa3", cursor="hand2", borderwidth=0, pady=0,
                  command=lambda c=character: show_details(c)).pack(anchor="w", padx=40, pady=1)


def show_empty_message():
    # Tells the writer there are no characters yet and shows three steps to get started.
    tk.Label(content, text="No characters yet.", font=("Arial", 14)).pack(pady=(10, 0))
    tk.Label(content, text="Get started in 3 steps:", font=("Arial", 12, "bold")).pack(pady=5)
    tk.Label(content, text="1. Click Add Character (top right).").pack()
    tk.Label(content, text="2. Type a name and a description, then click Add Character.").pack()
    tk.Label(content, text="3. Click Save so your characters are here next time.").pack()


def show_details(character):
    # Shows the Character Details screen (screen 4) with the full description of one character.
    clear_screen()
    tk.Button(content, text="\u2039 Back to Characters", relief="flat", fg="#1a4fa3", cursor="hand2",
              command=show_character_list).pack(anchor="w", padx=30, pady=10)
    tk.Label(content, text=character["name"], font=("Arial", 20)).pack(anchor="w", padx=40)
    tk.Label(content, text="DESCRIPTION", font=("Arial", 10, "bold")).pack(anchor="w", padx=40, pady=(15, 0))
    description = character["description"] or "No description was added."
    tk.Label(content, text=description, wraplength=600, justify="left").pack(anchor="w", padx=40, pady=5)
    tk.Label(content, text="Remind me to work on this character:", font=("Arial", 10, "bold")).pack(anchor="w", padx=40, pady=(15, 0))
    row = tk.Frame(content)
    row.pack(anchor="w", padx=40, pady=5)
    result_label = tk.Label(content, text="", fg="#1a4fa3")
    for text, wait in [("In 10 seconds", timedelta(seconds=10)), ("In 1 hour", timedelta(hours=1)),
                       ("Tomorrow", timedelta(days=1))]:
        tk.Button(row, text=text,
                  command=lambda w=wait: set_reminder(character, w, result_label)).pack(side="left", padx=(0, 8))
    result_label.pack(anchor="w", padx=40)
    tk.Label(content, text="Click Back to Characters to return to your list.").pack(anchor="w", padx=40, pady=20)


def show_character_list(found=None, term=""):
    # Shows the Character List screen (screen 2). After a search, found holds the matching characters.
    clear_screen()
    tk.Label(content, text="My Characters", font=("Arial", 20)).pack(pady=20)
    buttons = tk.Frame(content)
    buttons.pack(anchor="e", padx=40)
    tk.Button(buttons, text="\U0001F4BE Save", command=save_characters).pack(side="left", padx=5)
    tk.Button(buttons, text="+ Add Character", bg="#1a4fa3", fg="white",
              command=show_add_character).pack(side="left")
    tk.Label(content, text="Save not working? Press Ctrl+S.").pack(anchor="e", padx=40)
    tools = tk.Frame(content)
    tools.pack(fill="x", padx=40, pady=8)
    search_box = tk.Entry(tools, width=22)
    search_box.insert(0, term)
    search_box.pack(side="left")
    search_box.bind("<Return>", lambda event: search_characters(search_box.get()))
    tk.Button(tools, text="Search", command=lambda: search_characters(search_box.get())).pack(side="left", padx=5)
    tk.Button(tools, text="Show All", command=show_character_list).pack(side="left")
    tk.Button(tools, text="Export Text", command=lambda: export_characters("txt")).pack(side="right")
    tk.Button(tools, text="Export CSV", command=lambda: export_characters("csv")).pack(side="right", padx=5)
    if len(characters) == 0:
        show_empty_message()
    elif found is None:
        show_names(characters)
    elif len(found) == 0:
        tk.Label(content, text="No characters match your search. Click Show All to see everyone.").pack(pady=10)
    else:
        show_names(found)


def confirm_discard():
    # Shows the Discard popup (screen 7). Returns True only if the writer chooses Discard.
    answer = {"discard": False}
    popup = tk.Toplevel(window)
    popup.title("Discard this character?")
    popup.geometry("440x180")
    popup.transient(window)
    popup.grab_set()
    tk.Label(popup, text="Discard this character?", font=("Arial", 14, "bold")).pack(pady=(15, 5))
    tk.Label(popup, text="You typed something that has not been added. If you discard it, it is gone for good.",
             wraplength=400).pack(padx=15)
    buttons = tk.Frame(popup)
    buttons.pack(pady=15)

    def choose(discard):
        # Remembers the choice and closes the popup.
        answer["discard"] = discard
        popup.destroy()

    tk.Button(buttons, text="Keep Editing", bg="#1a4fa3", fg="white",
              command=lambda: choose(False)).pack(side="left", padx=10)
    tk.Button(buttons, text="Discard", bg="#b3261e", fg="white",
              command=lambda: choose(True)).pack(side="left", padx=10)
    popup.protocol("WM_DELETE_WINDOW", lambda: choose(False))
    window.wait_window(popup)
    return answer["discard"]


def leave_add_screen(name_box, description_box):
    # Leaves the Add Character screen. If something was typed, asks before throwing it away.
    typed = name_box.get().strip() != "" or description_box.get("1.0", "end").strip() != ""
    if not typed or confirm_discard():
        show_character_list()


def show_add_character():
    # Shows the Add Character screen (screen 5).
    clear_screen()
    tk.Button(content, text="\u2039 Back to Characters", relief="flat", fg="#1a4fa3", cursor="hand2",
              command=lambda: leave_add_screen(name_box, description_box)).pack(anchor="w", padx=30, pady=(10, 0))
    tk.Label(content, text="Add Character", font=("Arial", 20)).pack(pady=(5, 0))
    tk.Label(content, text="Nothing is added until you click Add Character. You can leave any time with Cancel.").pack(pady=5)
    tk.Label(content, text="Step 1: Type a name (required)", font=("Arial", 10, "bold")).pack(anchor="w", padx=40)
    name_box = tk.Entry(content, width=50)
    name_box.pack(anchor="w", padx=40, pady=3)
    suggest_row = tk.Frame(content)
    suggest_row.pack(anchor="w", padx=40)
    suggestions = tk.Frame(suggest_row)
    tk.Button(suggest_row, text="Suggest Names",
              command=lambda: suggest_names(name_box, suggestions)).pack(side="left")
    suggestions.pack(side="left", padx=8)
    tk.Label(suggestions, text="For example: Aria Windmere").pack(side="left")
    error_label = tk.Label(content, text="", fg="red")
    error_label.pack(anchor="w", padx=40)
    tk.Label(content, text="Step 2: Type a description", font=("Arial", 10, "bold")).pack(anchor="w", padx=40)
    tk.Label(content, text="Who are they? Looks, personality, history, anything you want to remember.").pack(anchor="w", padx=40)
    description_box = tk.Text(content, width=60, height=5)
    description_box.pack(anchor="w", padx=40, pady=3)
    tk.Label(content, text="Step 3: Click Add Character when you are done.", font=("Arial", 10, "bold")).pack(anchor="w", padx=40, pady=(8, 0))
    buttons = tk.Frame(content)
    buttons.pack(anchor="w", padx=40, pady=8)
    tk.Button(buttons, text="+ Add Character", bg="#1a4fa3", fg="white",
              command=lambda: add_character(name_box, description_box, error_label)).pack(side="left")
    tk.Button(buttons, text="Cancel",
              command=lambda: leave_add_screen(name_box, description_box)).pack(side="left", padx=10)
    tk.Label(content, text="Your new character is not in your save file until you click Save on the Characters page.").pack(anchor="w", padx=40)


def add_character(name_box, description_box, error_label):
    # Adds the new character to the list. If the name is blank, shows a message instead.
    name = name_box.get().strip()
    description = description_box.get("1.0", "end").strip()
    if name == "":
        error_label.config(text="A name is required. Please type a name for your character.")
    else:
        characters.append({"name": name, "description": description})
        update_status(False)
        show_character_list()


tk.Label(menu_bar, text="Worldkeeper", font=("Arial", 12, "bold"), bg="#e8e8e8").pack(side="left", padx=10, pady=5)
tk.Button(menu_bar, text="Characters", command=show_character_list).pack(side="right", padx=5, pady=5)
tk.Button(menu_bar, text="Home", command=show_welcome).pack(side="right", padx=5, pady=5)

window.bind("<Key>", handle_key)
show_welcome()
load_characters()
update_status(True)
window.after(5000, check_reminders)
window.mainloop()