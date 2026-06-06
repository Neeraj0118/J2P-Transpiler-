from tkinter import *
import shutil
import translator
import importlib
import time
from tkinter import filedialog
from enhancements import (
    postprocess_python_output,
    preprocess_java_source,
    validate_java_syntax,
    assemble_python_with_indentation,
)
from io import StringIO
from contextlib import redirect_stdout

file = ""
dark_mode = True

# ==== Window Setup ====
window = Tk()
window.title("Java to Python Translator")
window.geometry("1200x800")
window.minsize(1100, 740)

colors = {
    "dark": {
        "bg": "#0f111a",
        "panel": "#151a24",
        "panel_border": "#2a3140",
        "accent": "#6c7dff",
        "accent_alt": "#22d3ee",
        "text": "#e6edf3",
        "muted": "#9aa7b2",
        "editor_bg": "#0b0f18",
        "editor_border": "#2d3646",
        "editor_text": "#98e1ff",
        "output_text": "#e5e7eb",
        "button_text": "#ffffff",
    },
    "light": {
        "bg": "#f5f7fb",
        "panel": "#ffffff",
        "panel_border": "#e2e8f0",
        "accent": "#3b82f6",
        "accent_alt": "#06b6d4",
        "text": "#0f172a",
        "muted": "#475569",
        "editor_bg": "#0f172a",
        "editor_border": "#1f2937",
        "editor_text": "#e2e8f0",
        "output_text": "#0f172a",
        "button_text": "#ffffff",
    },
}

# ==== Layout Frames ====
container = Frame(window)
container.pack(fill=BOTH, expand=True, padx=16, pady=16)
container.columnconfigure(0, weight=3)
container.columnconfigure(1, weight=2)
container.rowconfigure(0, weight=1)

left_frame = Frame(container)
left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
left_frame.rowconfigure(0, weight=1)
left_frame.rowconfigure(1, weight=1)
left_frame.columnconfigure(0, weight=1)

right_frame = Frame(container)
right_frame.grid(row=0, column=1, sticky="nsew")
right_frame.rowconfigure(0, weight=0)
right_frame.rowconfigure(1, weight=1)
right_frame.columnconfigure(0, weight=1)

# ==== Card Helpers ====
def create_card(parent, title):
    card = Frame(parent, bd=0, highlightthickness=1)
    header = Frame(card, bd=0)
    header.pack(fill=X, padx=16, pady=(14, 6))
    title_label = Label(header, text=title, font=("Segoe UI", 12, "bold"))
    title_label.pack(side=LEFT)
    body = Frame(card, bd=0)
    body.pack(fill=BOTH, expand=True, padx=16, pady=(0, 16))
    return card, title_label, body

# ==== Java Card ====
java_card, java_title, java_body = create_card(left_frame, "Java Code")
java_card.grid(row=0, column=0, sticky="nsew", pady=(0, 16))
java_body.rowconfigure(0, weight=1)
java_body.columnconfigure(0, weight=1)

javaScroll = Scrollbar(java_body)
javaText = Text(
    java_body,
    height=18,
    width=60,
    yscrollcommand=javaScroll.set,
    font=("Consolas", 11),
    wrap=NONE,
    bd=0,
    highlightthickness=1,
)
javaText.insert(END, "Enter ERROR-FREE Java code")
javaScroll.pack(side=RIGHT, fill=Y)
javaText.pack(side=LEFT, fill=BOTH, expand=True)

# ==== Python Card ====
python_card, python_title, python_body = create_card(left_frame, "Python Code")
python_card.grid(row=1, column=0, sticky="nsew")
python_body.rowconfigure(0, weight=1)
python_body.columnconfigure(0, weight=1)

pythonScroll = Scrollbar(python_body)
pythonText = Text(
    python_body,
    height=18,
    width=60,
    yscrollcommand=pythonScroll.set,
    font=("Consolas", 11),
    wrap=NONE,
    bd=0,
    highlightthickness=1,
)
pythonText.insert(END, "PYTHON CODE")
pythonScroll.pack(side=RIGHT, fill=Y)
pythonText.pack(side=LEFT, fill=BOTH, expand=True)

# ==== Functions ====

def openFileToParse():
    try:
        filename = filedialog.askopenfile(title="Select File", filetypes=(("Java Files", "*.java"), ("Text Files", "*.txt")))
        file = filename.name
        f = open(file)
        javaText.delete("1.0", END)
        javaText.insert(END, f.read())
        resultsText.insert(END, f"You opened: {file}\n{'-'*40}\n")
    except Exception as e:
        resultsText.insert(END, "NO FILE SELECTED or ERROR\n" + str(e) + '\n' + '-'*40 + '\n')

def writeFile():
    text = javaText.get("1.0", END)
    with open("fileToParse.java", "w") as newFile:
        newFile.write(text)
    resultsText.insert(END, "Java Code saved as fileToParse.java\n" + '-'*40 + '\n')

def translateFile():
    pythonText.delete("1.0", END)
    java_source = javaText.get("1.0", END)
    errors = validate_java_syntax(java_source)
    if errors:
        resultsText.insert(END, "Syntax check failed:\n")
        for err in errors:
            resultsText.insert(END, f"- {err}\n")
        resultsText.insert(END, '-'*40 + '\n')
        return
    preprocessed = preprocess_java_source(java_source)
    with open("fileToParse.java", "w") as new_java_file:
        new_java_file.write(preprocessed)
    newFile = open("translatedFile.py", "w")
    start_time = time.perf_counter()
    translator.main()
    end_time = time.perf_counter()
    total_time = round(end_time - start_time, 4)
    transarr = translator.transarr
    shutil.os.remove("fileToParse.java")

    assembled = assemble_python_with_indentation(transarr)
    assembled = postprocess_python_output(assembled)
    pythonText.insert(END, assembled)
    newFile.write(assembled)

    importlib.reload(translator)
    resultsText.insert(END, f"Translated to Python.\nTime taken: {total_time} sec\n{'-'*40}\n")
    newFile.close()

def runTransFile():
    tf = StringIO()
    try:
        import translatedFile
        with redirect_stdout(tf):
            importlib.reload(translatedFile)
        resultsText.insert(END, "Output of translated file:\n")
        resultsText.insert(END, tf.getvalue())
    except Exception as e:
        resultsText.insert(END, f"Error running translated file:\n{e}\n")
    resultsText.insert(END, '-'*40 + '\n')

def clearAll():
    javaText.delete("1.0", END)
    pythonText.delete("1.0", END)
    resultsText.delete("1.0", END)

def apply_theme():
    theme = colors["dark" if dark_mode else "light"]
    window.configure(bg=theme["bg"])
    container.configure(bg=theme["bg"])
    left_frame.configure(bg=theme["bg"])
    right_frame.configure(bg=theme["bg"])

    for card in (java_card, python_card, controls_card, output_card):
        card.configure(bg=theme["panel"], highlightbackground=theme["panel_border"])
    for header in (java_title, python_title, controls_title, output_title):
        header.configure(bg=theme["panel"], fg=theme["text"])
    for body in (java_body, python_body, controls_body, output_body):
        body.configure(bg=theme["panel"])

    javaText.configure(
        bg=theme["editor_bg"],
        fg=theme["editor_text"],
        insertbackground=theme["editor_text"],
        highlightbackground=theme["editor_border"],
    )
    pythonText.configure(
        bg=theme["editor_bg"],
        fg=theme["editor_text"],
        insertbackground=theme["editor_text"],
        highlightbackground=theme["editor_border"],
    )
    resultsText.configure(
        bg=theme["editor_bg"],
        fg=theme["output_text"],
        insertbackground=theme["output_text"],
        highlightbackground=theme["editor_border"],
    )
    javaScroll.configure(
        troughcolor=theme["panel"],
        bg=theme["panel_border"],
        activebackground=theme["accent_alt"],
    )
    pythonScroll.configure(
        troughcolor=theme["panel"],
        bg=theme["panel_border"],
        activebackground=theme["accent_alt"],
    )
    resultsScroll.configure(
        troughcolor=theme["panel"],
        bg=theme["panel_border"],
        activebackground=theme["accent_alt"],
    )
    for button in buttons:
        button.configure(
            fg=theme["button_text"],
            bd=0,
            relief="flat",
            highlightthickness=0,
            activeforeground=theme["button_text"],
        )

def toggleTheme():
    global dark_mode
    dark_mode = not dark_mode
    apply_theme()

# ==== Controls Card ====
controls_card, controls_title, controls_body = create_card(right_frame, "Controls")
controls_card.grid(row=0, column=0, sticky="ew", pady=(0, 16))
controls_body.columnconfigure(0, weight=1)

button_font = ("Segoe UI", 10, "bold")
button_params = {"font": button_font, "pady": 8}
buttons = []

def add_button(label, cmd, bg):
    btn = Button(controls_body, text=label, command=cmd, bg=bg, **button_params)
    btn.pack(fill=X, pady=6)
    buttons.append(btn)

add_button("OPEN FILE", openFileToParse, "#1f9254")
add_button("WRITE FILE", writeFile, "#2f4ed7")
add_button("TRANSLATE", translateFile, "#f0b429")
add_button("RUN", runTransFile, "#c2415a")
add_button("CLEAR ALL", clearAll, "#f97316")
add_button("TOGGLE THEME", toggleTheme, "#7c3aed")

# ==== Output Card ====
output_card, output_title, output_body = create_card(right_frame, "Translation Output")
output_card.grid(row=1, column=0, sticky="nsew")
output_body.rowconfigure(0, weight=1)
output_body.columnconfigure(0, weight=1)

resultsScroll = Scrollbar(output_body)
resultsText = Text(
    output_body,
    height=10,
    width=55,
    yscrollcommand=resultsScroll.set,
    font=("Consolas", 11),
    wrap=WORD,
    bd=0,
    highlightthickness=1,
)
resultsScroll.pack(side=RIGHT, fill=Y)
resultsText.pack(side=LEFT, fill=BOTH, expand=True)

apply_theme()

# ==== Main Loop ====
window.mainloop()
