import tkinter as tk
from iphonephotosync.gui import App
from iphonephotosync.config import AppConfig
import iphonephotosync.gui as gui
gui.load_config=lambda: AppConfig(check_updates=False)
root=tk.Tk()
root.title('RatioSync • Design review')
root.geometry('1080x850')
root.minsize(990,780)
app=App(root,background=False)
root.mainloop()
