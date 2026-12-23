"""Separate desktop process. There is deliberately no CLI or environment approval switch."""
import json
import sys
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


def ask(data):
    root = tk.Tk()
    root.title("PatchPilot | Final developer confirmation")
    root.geometry("780x600")
    root.minsize(540, 400)
    root.attributes("-topmost", True)
    root.after(600, lambda: root.attributes("-topmost", False))
    root.after(180000, root.destroy)
    root.bind("<Escape>", lambda _: root.destroy())
    panel = ttk.Frame(root, padding=18)
    panel.pack(fill="both", expand=True)
    rollback = data["action"] == "rollback"
    verb = "Rollback" if rollback else "Apply"
    ttk.Label(panel, text=verb + " this exact local change?", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    ttk.Label(panel, text=f"{data['id']}  ·  Revision {data['revision']}  ·  {data['risk']} risk  ·  {data['reviewer']}").pack(anchor="w")
    ttk.Label(panel, text=data["effect"] + "  ·  " + data["target"], wraplength=720).pack(anchor="w", pady=8)
    ttk.Label(panel, text="No commit, merge or deployment. Cancel if the file or change is unexpected.").pack(anchor="w")
    bottom = ttk.Frame(panel)
    bottom.pack(side="bottom", fill="x", pady=6)
    accepted = False

    def approve():
        nonlocal accepted
        accepted = True
        root.destroy()

    cancel = ttk.Button(bottom, text="Cancel", command=root.destroy)
    cancel.pack(side="left")
    cancel.focus_set()
    ttk.Button(bottom, text="Confirm " + verb.lower(), command=approve).pack(side="right")
    box = ScrolledText(panel, font=("Consolas", 10), wrap="char", padx=8, pady=8)
    box.pack(expand=True, fill="both", pady=8)
    box.tag_configure("add", background="#dcfce7")
    box.tag_configure("remove", background="#fee2e2")
    for line in data["diff"].splitlines():
        box.insert("end", line + "\n", "add" if line.startswith("+") else "remove" if line.startswith("-") else "")
    box.insert("end", "\nOriginal SHA-256  " + data["before"] + "\nProposed SHA-256  " + data["after"])
    box.configure(state="disabled")
    root.mainloop()
    return accepted


if __name__ == "__main__":
    request = json.load(sys.stdin)
    if ask(request):
        print(request["nonce"])
