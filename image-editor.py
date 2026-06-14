import tkinter as tk
from tkinter import filedialog, colorchooser, messagebox
import ttkbootstrap as b
from ttkbootstrap.dialogs import Messagebox, Querybox
from PIL import Image, ImageTk, ImageDraw, ImageOps, ImageFilter, ImageEnhance
import math
import json
import base64
import io
import os
import numpy as np
import cv2
import time # For progress bar updates
from datetime import datetime
import collections # For Magic Wand

# --- Configurable Limits ---
MAX_IMAGES = 100 # Max images you can open at once
MAX_AUTOMATION_STEPS = 10 # Max steps in an automation sequence
MAX_AUTOMATIONS = 10 # Max number of automation sequences you can save

class ImageEditor(b.Window):
    def __init__(self):
        # 1. Initialize with a ttkbootstrap theme
        super().__init__(themename="darkly")
        
        # --- NEW: Hide main window to start ---
        self.withdraw() # Hide main window
        
        self.title("Image Editor")
        self.geometry("1600x900")

        # --- App State ---
        self.image_sessions = {} # Will store all open image data by ID
        self.active_session_id = None
        self.image_id_counter = 0
        self.image_tk_refs = [] # Keep thumbnail references
        
        self.zoom_level = 1.0
        self.min_zoom = 0.1
        self.max_zoom = 10.0
        self.display_image = None
        self.image_on_canvas = None
        
        self.current_tool = "None" # Initialize as string "None"
        self.selection_data = {}
        self.selection_visual = None
        self.selection_visual_tk = None # For magic wand overlay
        
        # --- Saved Parts State ---
        self.temp_saved_parts = []
        self.perm_saved_parts = [] # List of {"name": str, "image": PIL.Image}
        self.filtered_perm_parts = [] # List of {"name": str, "image": PIL.Image}
        self.perm_save_file = "image_editor_saved_parts.json"
        self.temp_parts_buttons = [] # To manage selection style
        self.perm_parts_buttons = [] # To manage selection style
        self.temp_tk_images = [] # Keep references
        self.perm_tk_images = [] # Keep references
        self.selected_part_index = None
        self.selected_part_type = None # 'temp' or 'perm'
        
        # --- Tool Colors ---
        self.picked_color_rgb = (255, 255, 255) # For color replacement (FROM)
        self.replace_color_rgb = (255, 0, 0)    # For color replacement (TO)
        self.paint_color_rgb = (255, 0, 0)      # For Paint Brush
        
        # --- Paste State ---
        self.paste_preview_id = None
        self.current_paste_img_tk = None
        self.current_paste_img_original = None # The part before transform
        self.current_paste_img_transformed = None # The part after scale/rotate
        self.current_paste_pos = (0, 0)
        self.paste_scale_var = tk.DoubleVar(value=1.0)
        self.paste_rotation_var = tk.IntVar(value=0)

        # --- Brush State ---
        self.brush_size_var = tk.IntVar(value=30)
        self.brush_strength_var = tk.IntVar(value=50) # For Opacity (Paint) or Strength (Dodge/Burn)
        self.brush_stroke_points = []
        self.brush_preview_lines = []
        self.brush_layer = None
        self.brush_preview_image = None
        self.last_brush_point = None 
        
        # --- Adjustment/Threshold State ---
        self.color_threshold_var = tk.IntVar(value=30) # Used by Wand and Color Replace
        self.brightness_var = tk.DoubleVar(value=1.0)
        self.contrast_var = tk.DoubleVar(value=1.0)
        self.saturation_var = tk.DoubleVar(value=1.0)
        self.vibrance_var = tk.DoubleVar(value=0.0) # New: 0-100 scale
        self.red_var = tk.DoubleVar(value=1.0)
        self.green_var = tk.DoubleVar(value=1.0)
        self.blue_var = tk.DoubleVar(value=1.0)
        
        # --- New Undo/Redo State ---
        # Note: Undo/Redo stacks are now stored PER SESSION
        self.max_undo_states = 20

        # --- Filter State ---
        self.perm_parts_filter_var = tk.StringVar()
        
        # --- Keypress State ---
        # self.keys_pressed = set() # No longer needed for simple keybinds

        # --- Automation State (FIX) ---
        self.automations = {} # Dict to hold multiple automation lists
        self.automation_save_file = "image_editor_automations.json" # New save file
        self.automation_output_dir = None
        self.automation_check_vars = {} # To hold checkbutton states
        # --- End Fix ---

        # --- UI Setup ---
        self.setup_gui()
        self.load_permanent_parts() # Load parts after UI is built
        self.load_automations() # Load saved automations
        self.bind_canvas_events()
        
        # --- NEW: Bind global keys ---
        self.bind_global_keys()
        self.perm_parts_filter_var.trace_add("write", self.on_perm_parts_filter_change)
        
        self.update_status("Ready. Please open an image.")
        
        # --- Run Splash Screen ---
        self.create_splash_screen()

    def create_splash_screen(self):
        self.splash = b.Toplevel(self)
        self.splash.overrideredirect(True) # Frameless
        
        # Get screen dimensions
        screen_width = self.splash.winfo_screenwidth()
        screen_height = self.splash.winfo_screenheight()
        
        # Window dimensions
        window_width = 850
        window_height = 300
        
        # Calculate center position
        x = (screen_width - window_width) // 2
        y = (screen_height - window_height) // 2
        
        # Set geometry with position
        self.splash.geometry(f"{window_width}x{window_height}+{x}+{y}")
        
        splash_frame = b.Frame(self.splash, bootstyle="primary", padding=20)
        splash_frame.pack(fill=tk.BOTH, expand=True)
        
        b.Label(splash_frame, text="Image Editor & Augmentation Tool", bootstyle="inverse-primary", font=("Helvetica", 28, "bold")).pack(pady=20)
        b.Label(splash_frame, text="By Hanzala", bootstyle="inverse-primary", font=("Helvetica", 14)).pack(pady=5)
        
        self.splash_progress = b.Progressbar(splash_frame, mode='determinate', bootstyle="light-striped")
        self.splash_progress.pack(fill=tk.X, padx=20, pady=30)
        
        self.splash.attributes("-alpha", 0.0) # Start transparent
        self.splash.lift()
        
        self.after(100, self.fade_in_splash)

    def fade_in_splash(self, alpha=0.0):
        if alpha < 1.0:
            alpha += 0.05
            self.splash.attributes("-alpha", alpha)
            self.after(25, self.fade_in_splash, alpha)
        else:
            self.splash.attributes("-alpha", 1.0)
            self.run_splash_progress()

    def run_splash_progress(self, val=0):
        if val < 100:
            val += 1
            self.splash_progress['value'] = val  
            self.after(15, self.run_splash_progress, val)
        else:
            self.splash_progress['value'] = 100  # Ensure it stays at 100
            self.after(500, self.fade_out_splash)

    def fade_out_splash(self, alpha=1.0):
        if alpha > 0.0:
            alpha -= 0.05
            self.splash.attributes("-alpha", alpha)
            self.after(25, self.fade_out_splash, alpha)
        else:
            self.splash.destroy()
            self.deiconify() # Show main window
            self.lift()

    def setup_gui(self):
        # Main layout: [Left Sidebar] | [Main Content] | [Right Sidebar]
        main_frame = b.Frame(self, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Left Sidebar ---
        left_sidebar = b.Frame(main_frame, width=350)
        left_sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        
        # --- New Undo/Redo Frame ---
        undo_redo_frame = b.Frame(left_sidebar)
        undo_redo_frame.pack(fill=tk.X, pady=5, padx=5)
        self.undo_button = b.Button(undo_redo_frame, text="↩ Undo (Ctrl+Z)", command=self.undo, bootstyle="secondary", state=tk.DISABLED)
        self.undo_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.redo_button = b.Button(undo_redo_frame, text="↪ Redo (Ctrl+Y)", command=self.redo, bootstyle="secondary", state=tk.DISABLED)
        self.redo_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        
        # --- Add Scrollbar to Sidebar ---
        self.sidebar_canvas = tk.Canvas(left_sidebar, highlightthickness=0, background=self.style.colors.bg)
        sidebar_scrollbar = b.Scrollbar(left_sidebar, orient=tk.VERTICAL, command=self.sidebar_canvas.yview)
        self.scrollable_sidebar_frame = b.Frame(self.sidebar_canvas)
        
        self.sidebar_frame_window = self.sidebar_canvas.create_window((0, 0), window=self.scrollable_sidebar_frame, anchor="nw")
        
        self.scrollable_sidebar_frame.bind("<Configure>", self.on_sidebar_configure)
        self.sidebar_canvas.bind("<Configure>", self.on_sidebar_canvas_configure)
        
        self.sidebar_canvas.configure(yscrollcommand=sidebar_scrollbar.set)
        
        sidebar_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.sidebar_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # --- End Scrollbar Setup ---

        # --- All sidebar content now goes into self.scrollable_sidebar_frame ---
        
        # File Operations
        file_frame = b.Labelframe(self.scrollable_sidebar_frame, text="📁 File", padding=10)
        file_frame.pack(fill=tk.X, pady=5, padx=5)
        
        b.Button(file_frame, text="Open Image(s)", command=self.open_image, bootstyle="primary").pack(fill=tk.X, pady=2)
        
        # --- UI REARRANGE: Row for Save/Close All ---
        save_close_frame = b.Frame(file_frame)
        save_close_frame.pack(fill=tk.X, pady=2)
        
        self.save_all_button = b.Button(save_close_frame, text="Save All Edits", command=self.save_all_images, bootstyle="primary-outline", state=tk.DISABLED)
        self.save_all_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        
        b.Button(save_close_frame, text="Close All Images", command=self.close_all_images, bootstyle="danger-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))
        # --- End row ---
        
        # Editing Tools
        tools_frame = b.Labelframe(self.scrollable_sidebar_frame, text="🛠️ Editing Tools", padding=10)
        tools_frame.pack(fill=tk.X, pady=5, padx=5)

        # Basic Adjustments
        basic_tools = b.Frame(tools_frame)
        basic_tools.pack(fill=tk.X, pady=(0, 5))
        b.Button(basic_tools, text="⚫ Grayscale", command=self.apply_grayscale, bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(basic_tools, text="🔄 Reset", command=self.reset_image, bootstyle="danger-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Rotation
        rotation_frame = b.Frame(tools_frame)
        rotation_frame.pack(fill=tk.X, pady=5)
        b.Label(rotation_frame, text="Rotation:").pack(side=tk.LEFT, padx=5, anchor='w')
        b.Button(rotation_frame, text="↻ 90°", command=lambda: self.rotate_image(90), bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(rotation_frame, text="↻ 180°", command=lambda: self.rotate_image(180), bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # --- NEW: Resize Button ---
        resize_frame = b.Frame(tools_frame)
        resize_frame.pack(fill=tk.X, pady=5)
        b.Button(resize_frame, text="📏 Resize (Ctrl+R)", command=self.open_resize_dialog, bootstyle="secondary").pack(fill=tk.X, padx=2)
        # ---

        # Selection Tools
        selection_frame = b.Labelframe(self.scrollable_sidebar_frame, text="Tools", padding=10)
        selection_frame.pack(fill=tk.X, pady=5, padx=5)
        self.tool_var = tk.StringVar(self)
        tool_buttons = [
            # ("None", "None"), # REMOVED as per request
            ("▭ Rect (R)", "rectangle"),
            ("◯ Circle (C)", "circle"),
            ("✏️ Lasso (L)", "lasso"),
            ("🪄 Wand (W)", "wand"), # Re-enabled this tool
            ("🖌️ Paint (P)", "paint"),
            ("🔥 Burn (B)", "burn"),
            ("✨ Dodge (D)", "dodge"),
            ("🌀 Soften (S)", "soften"), 
            ("🖼️ Brush (I)", "image_brush"), # Renamed for clarity
            ("📋 Paste (V)", "paste")
        ]
        for text, tool in tool_buttons:
            b.Radiobutton(selection_frame, text=text, variable=self.tool_var, value=tool, command=self.set_tool).pack(anchor=tk.W, pady=2)
        self.tool_var.set("None")
        
        # Add "Done" buttons
        self.done_pasting_button = b.Button(selection_frame, text="✅ Done Pasting (Enter)", command=self.finalize_paste, state=tk.DISABLED, bootstyle="success")
        self.done_pasting_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
        self.done_brushing_button = b.Button(selection_frame, text="✅ Done Brushing (Enter)", command=self.finalize_brushing, state=tk.DISABLED, bootstyle="success")
        self.done_brushing_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
        
        # --- NEW: Hide buttons initially ---
        self.done_pasting_button.pack_forget()
        self.done_brushing_button.pack_forget()


        # --- New Brush Settings (Initially hidden) ---
        self.brush_controls_frame = b.Labelframe(self.scrollable_sidebar_frame, text="🖌️ Brush Settings", padding=10)
        
        size_frame = b.Frame(self.brush_controls_frame)
        self.brush_size_label = b.Label(size_frame, text=f"Size: {self.brush_size_var.get()}px")
        self.brush_size_label.pack(side=tk.LEFT)
        self.brush_size_slider = b.Scale(size_frame, from_=1, to=200, variable=self.brush_size_var, command=lambda v: self.brush_size_label.config(text=f"Size: {int(float(v))}px"))
        self.brush_size_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        size_frame.pack(fill=tk.X, pady=2)
        
        strength_frame = b.Frame(self.brush_controls_frame)
        self.brush_strength_label = b.Label(strength_frame, text=f"Strength: {self.brush_strength_var.get()}%")
        self.brush_strength_label.pack(side=tk.LEFT)
        self.brush_strength_slider = b.Scale(strength_frame, from_=1, to=100, variable=self.brush_strength_var, command=lambda v: self.update_brush_strength_label(int(float(v))))
        self.brush_strength_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        strength_frame.pack(fill=tk.X, pady=2)

        self.paint_color_frame = b.Frame(self.brush_controls_frame)
        self.paint_color_frame.pack(fill=tk.X, pady=5)
        self.paint_color_preview = tk.Label(self.paint_color_frame, text="      ", background="#FF0000", relief=tk.SUNKEN, borderwidth=1)
        self.paint_color_preview.pack(side=tk.LEFT, padx=5)
        b.Button(self.paint_color_frame, text="Choose", command=self.pick_paint_color, bootstyle="secondary").pack(side=tk.LEFT, padx=2)
        b.Button(self.paint_color_frame, text="Pick 🎨", command=lambda: self.set_picker_tool("paint"), bootstyle="secondary-outline").pack(side=tk.LEFT, padx=2)
        
        # --- Paste Controls (Initially hidden) ---
        self.paste_controls_frame = b.Labelframe(self.scrollable_sidebar_frame, text="📋 Paste/Brush Controls", padding=10)
        
        scale_frame = b.Frame(self.paste_controls_frame)
        self.scale_label = b.Label(scale_frame, text="Scale: 100%")
        self.scale_label.pack(side=tk.LEFT)
        self.paste_scale_slider = b.Scale(scale_frame, from_=0.2, to=2.0, variable=self.paste_scale_var, command=self.on_paste_transform_change)
        self.paste_scale_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        scale_frame.pack(fill=tk.X, pady=2)
        
        rot_frame = b.Frame(self.paste_controls_frame)
        self.rot_label = b.Label(rot_frame, text="Rotation: 0°")
        self.rot_label.pack(side=tk.LEFT)
        self.paste_rotation_slider = b.Scale(rot_frame, from_=0, to=360, variable=self.paste_rotation_var, command=self.on_paste_transform_change)
        self.paste_rotation_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        rot_frame.pack(fill=tk.X, pady=2)

        # Selection Actions
        self.actions_frame = b.Labelframe(self.scrollable_sidebar_frame, text="Actions (if selected)", padding=10)
        self.actions_frame.pack(fill=tk.X, pady=5, padx=5)
        
        # --- UI REARRANGE: New row for Crop/Copy/Cut ---
        ccc_frame = b.Frame(self.actions_frame)
        ccc_frame.pack(fill=tk.X, pady=2)
        
        b.Button(ccc_frame, text="✂️ Crop (Shift+C)", command=self.crop_selection, bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(ccc_frame, text="📋 Copy (Ctrl+C)", command=self.copy_selection, bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(ccc_frame, text="✂️ Cut (Ctrl+X)", command=self.cut_selection, bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        # --- End row ---
        
        # --- New button for Save Selection ---
        b.Button(self.actions_frame, text="🔒 Save (Ctrl+S)", command=self.save_selection_to_perm, bootstyle="success-outline").pack(fill=tk.X, pady=2)

        # --- New Image Adjustments Panel ---
        self.adjust_frame = b.Labelframe(self.scrollable_sidebar_frame, text="🎨 Image Adjustments", padding=10)
        self.adjust_frame.pack(fill=tk.X, pady=5, padx=5)
        
        # Brightness
        bright_frame = b.Frame(self.adjust_frame)
        self.bright_label = b.Label(bright_frame, text=f"Brightness: {self.brightness_var.get():.2f}")
        self.bright_label.pack(side=tk.LEFT)
        bright_slider = b.Scale(bright_frame, from_=0.1, to=2.0, variable=self.brightness_var, command=lambda v: self.bright_label.config(text=f"Brightness: {float(v):.2f}"))
        bright_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        bright_frame.pack(fill=tk.X, pady=2)
        
        # Contrast
        contrast_frame = b.Frame(self.adjust_frame)
        self.contrast_label = b.Label(contrast_frame, text=f"Contrast: {self.contrast_var.get():.2f}")
        self.contrast_label.pack(side=tk.LEFT)
        contrast_slider = b.Scale(contrast_frame, from_=0.1, to=2.0, variable=self.contrast_var, command=lambda v: self.contrast_label.config(text=f"Contrast: {float(v):.2f}"))
        contrast_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        contrast_frame.pack(fill=tk.X, pady=2)
        
        # Saturation
        sat_frame = b.Frame(self.adjust_frame)
        self.sat_label = b.Label(sat_frame, text=f"Saturation: {self.saturation_var.get():.2f}")
        self.sat_label.pack(side=tk.LEFT)
        sat_slider = b.Scale(sat_frame, from_=0.0, to=2.0, variable=self.saturation_var, command=lambda v: self.sat_label.config(text=f"Saturation: {float(v):.2f}"))
        sat_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        sat_frame.pack(fill=tk.X, pady=2)

        # --- NEW Vibrance SLIDER ---
        vib_frame = b.Frame(self.adjust_frame)
        self.vibrance_label = b.Label(vib_frame, text=f"Vibrance: {self.vibrance_var.get():.1f}")
        self.vibrance_label.pack(side=tk.LEFT)
        vibrance_slider = b.Scale(vib_frame, from_=0.0, to=100.0, variable=self.vibrance_var, command=lambda v: self.vibrance_label.config(text=f"Vibrance: {float(v):.1f}"))
        vibrance_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        vib_frame.pack(fill=tk.X, pady=2)
        
        # --- NEW RGB SLIDERS ---
        # Red
        red_frame = b.Frame(self.adjust_frame)
        self.red_label = b.Label(red_frame, text=f"Red: {self.red_var.get():.2f}")
        self.red_label.pack(side=tk.LEFT)
        red_slider = b.Scale(red_frame, from_=0.0, to=2.0, variable=self.red_var, command=lambda v: self.red_label.config(text=f"Red: {float(v):.2f}"))
        red_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        red_frame.pack(fill=tk.X, pady=2)

        # Green
        green_frame = b.Frame(self.adjust_frame)
        self.green_label = b.Label(green_frame, text=f"Green: {self.green_var.get():.2f}")
        self.green_label.pack(side=tk.LEFT)
        green_slider = b.Scale(green_frame, from_=0.0, to=2.0, variable=self.green_var, command=lambda v: self.green_label.config(text=f"Green: {float(v):.2f}"))
        green_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        green_frame.pack(fill=tk.X, pady=2)
        
        # Blue
        blue_frame = b.Frame(self.adjust_frame)
        self.blue_label = b.Label(blue_frame, text=f"Blue: {self.blue_var.get():.2f}")
        self.blue_label.pack(side=tk.LEFT)
        blue_slider = b.Scale(blue_frame, from_=0.0, to=2.0, variable=self.blue_var, command=lambda v: self.blue_label.config(text=f"Blue: {float(v):.2f}"))
        blue_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        blue_frame.pack(fill=tk.X, pady=2)
        # --- END RGB SLIDERS ---
        
        # Apply/Reset Buttons
        adj_btn_frame = b.Frame(self.adjust_frame)
        b.Button(adj_btn_frame, text="Apply Adjustments", command=self.apply_image_adjustments, bootstyle="primary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(adj_btn_frame, text="Reset Sliders", command=self.reset_image_adjustments, bootstyle="secondary-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        adj_btn_frame.pack(fill=tk.X, pady=(5,0))
        # --- End Adjustments Panel ---

        # Color Replacement
        color_replace_frame = b.Labelframe(self.scrollable_sidebar_frame, text="Color Replacement", padding=10)
        color_replace_frame.pack(fill=tk.X, pady=5, padx=5)
        
        picked_color_frame = b.Frame(color_replace_frame)
        picked_color_frame.pack(fill=tk.X, pady=2)
        b.Label(picked_color_frame, text="From:").pack(side=tk.LEFT)
        self.picked_color_preview = tk.Label(picked_color_frame, text="      ", background="#FFFFFF", relief=tk.SUNKEN, borderwidth=1)
        self.picked_color_preview.pack(side=tk.LEFT, padx=5)
        b.Button(picked_color_frame, text="Pick 🎨", command=lambda: self.set_picker_tool("from"), bootstyle="secondary-outline").pack(side=tk.LEFT, padx=2)

        replace_color_frame = b.Frame(color_replace_frame)
        replace_color_frame.pack(fill=tk.X, pady=2)
        b.Label(replace_color_frame, text="To:   ").pack(side=tk.LEFT, padx=(3, 0))
        self.replace_color_preview = tk.Label(replace_color_frame, text="      ", background="#FF0000", relief=tk.SUNKEN, borderwidth=1)
        self.replace_color_preview.pack(side=tk.LEFT, padx=5)
        b.Button(replace_color_frame, text="Choose", command=self.pick_replace_color, bootstyle="secondary").pack(side=tk.LEFT, padx=2)
        b.Button(replace_color_frame, text="Pick 🎨", command=lambda: self.set_picker_tool("to"), bootstyle="secondary-outline").pack(side=tk.LEFT, padx=2)
        
        thresh_frame = b.Frame(color_replace_frame)
        self.thresh_label = b.Label(thresh_frame, text=f"Threshold: {self.color_threshold_var.get()}")
        self.thresh_label.pack(side=tk.LEFT, padx=(0, 5))
        thresh_slider = b.Scale(thresh_frame, from_=0, to=100, variable=self.color_threshold_var, command=self.on_threshold_change)
        thresh_slider.pack(fill=tk.X, expand=True)
        thresh_frame.pack(fill=tk.X, pady=(5,0))
        
        # --- New: Selection Hint ---
        b.Label(color_replace_frame, text="Note: Applies to selection if one is active.", bootstyle="inverse-light").pack(pady=(5,0))
        
        b.Button(color_replace_frame, text="Apply Color Change", command=self.replace_color_advanced, bootstyle="primary").pack(fill=tk.X, pady=5)
        
        # --- Main Content ---
        content_frame = b.Frame(main_frame)
        content_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Canvas for Image
        canvas_frame = b.Labelframe(content_frame, text="🖼️ Image Editor", padding=10)
        canvas_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.canvas = tk.Canvas(canvas_frame, background="#505050", highlightthickness=0) # Darker canvas bg
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # --- Saved Parts Notebook ---
        self.parts_notebook = b.Notebook(content_frame)
        self.parts_notebook.pack(fill=tk.X, pady=5)

        # --- Temporary Parts Tab ---
        temp_parts_tab = b.Frame(self.parts_notebook, padding=5)
        self.parts_notebook.add(temp_parts_tab, text="💾 Temporary Parts")
        
        # --- UPDATED: Vertical Scroll for Temp Parts ---
        self.temp_parts_canvas = tk.Canvas(temp_parts_tab, highlightthickness=0, background=self.style.colors.inputbg)
        temp_parts_scrollbar = b.Scrollbar(temp_parts_tab, orient=tk.VERTICAL, command=self.temp_parts_canvas.yview)
        self.temp_parts_grid_frame = b.Frame(self.temp_parts_canvas)
        
        self.temp_parts_grid_frame.bind("<Configure>", lambda e: self.temp_parts_canvas.configure(scrollregion=self.temp_parts_canvas.bbox("all")))
        self.temp_parts_canvas_window = self.temp_parts_canvas.create_window((0, 0), window=self.temp_parts_grid_frame, anchor="nw")
        self.temp_parts_canvas.configure(yscrollcommand=temp_parts_scrollbar.set, borderwidth=0)
        self.temp_parts_canvas.bind("<Configure>", self.on_parts_canvas_configure)
        
        temp_parts_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.temp_parts_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # --- End Update ---

        # --- Permanent Parts Tab ---
        perm_parts_tab = b.Frame(self.parts_notebook, padding=5)
        self.parts_notebook.add(perm_parts_tab, text="🔒 Permanent Parts")

        # --- NEW: Filter/Search Bar ---
        perm_filter_frame = b.Frame(perm_parts_tab)
        perm_filter_frame.pack(fill=tk.X, pady=(0, 5))
        b.Label(perm_filter_frame, text="Filter:").pack(side=tk.LEFT, padx=5)
        filter_entry = b.Entry(perm_filter_frame, textvariable=self.perm_parts_filter_var)
        filter_entry.pack(fill=tk.X, expand=True)
        # ---

        # --- UPDATED: Vertical Scroll for Perm Parts ---
        self.perm_parts_canvas = tk.Canvas(perm_parts_tab, highlightthickness=0, background=self.style.colors.inputbg)
        perm_parts_scrollbar = b.Scrollbar(perm_parts_tab, orient=tk.VERTICAL, command=self.perm_parts_canvas.yview)
        self.perm_parts_grid_frame = b.Frame(self.perm_parts_canvas)

        self.perm_parts_grid_frame.bind("<Configure>", lambda e: self.perm_parts_canvas.configure(scrollregion=self.perm_parts_canvas.bbox("all")))
        self.perm_parts_canvas_window = self.perm_parts_canvas.create_window((0, 0), window=self.perm_parts_grid_frame, anchor="nw")
        self.perm_parts_canvas.configure(yscrollcommand=perm_parts_scrollbar.set, borderwidth=0)
        self.perm_parts_canvas.bind("<Configure>", self.on_parts_canvas_configure)

        perm_parts_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.perm_parts_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # --- End Update ---
        # --- End Saved Parts ---
        
        # --- NEW RIGHT SIDEBAR ---
        right_sidebar = b.Frame(main_frame, width=250)
        right_sidebar.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        
        right_notebook = b.Notebook(right_sidebar)
        right_notebook.pack(fill=tk.BOTH, expand=True)
        
        # --- Images Tab ---
        images_tab = b.Frame(right_notebook, padding=5)
        right_notebook.add(images_tab, text="🏞️ Images")
        
        # Canvas and Scrollbar for Image Thumbnails
        self.images_canvas = tk.Canvas(images_tab, highlightthickness=0, background=self.style.colors.inputbg)
        images_scrollbar = b.Scrollbar(images_tab, orient=tk.VERTICAL, command=self.images_canvas.yview)
        self.images_list_frame = b.Frame(self.images_canvas)
        
        self.images_list_frame.bind("<Configure>", lambda e: self.images_canvas.configure(scrollregion=self.images_canvas.bbox("all")))
        self.images_canvas_window = self.images_canvas.create_window((0, 0), window=self.images_list_frame, anchor="nw")
        self.images_canvas.configure(yscrollcommand=images_scrollbar.set, borderwidth=0)
        
        images_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.images_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.images_canvas.bind("<Configure>", self.on_images_canvas_configure)

        
        # --- Automation Tab ---
        automation_tab = b.Frame(right_notebook, padding=5)
        right_notebook.add(automation_tab, text="🤖 Automation")
        
        # --- Automation Management Frame ---
        auto_manage_frame = b.Labelframe(automation_tab, text="Manage Sequences", padding=10)
        auto_manage_frame.pack(fill=tk.X, pady=5)
        
        # Buttons row
        buttons_frame = b.Frame(auto_manage_frame)
        buttons_frame.pack(fill=tk.X, pady=(0, 5))
        
        b.Button(buttons_frame, text="New", command=self.new_automation_sequence, bootstyle="primary-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        b.Button(buttons_frame, text="Rename", command=self.rename_automation_sequence, bootstyle="secondary-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        b.Button(buttons_frame, text="Delete", command=self.delete_automation_sequence, bootstyle="danger-outline").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))
        
        # Dropdown below buttons
        self.automation_selector_var = tk.StringVar()
        self.automation_selector = b.Combobox(auto_manage_frame, textvariable=self.automation_selector_var, state="readonly")
        self.automation_selector.pack(fill=tk.X, pady=2)
        self.automation_selector.bind("<<ComboboxSelected>>", self.on_automation_select)
        
        # --- Automation Steps Frame ---
        auto_steps_frame = b.Labelframe(automation_tab, text="Sequence Steps", padding=10)
        auto_steps_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        auto_steps_controls = b.Frame(auto_steps_frame)
        auto_steps_controls.pack(fill=tk.X)
        b.Button(auto_steps_controls, text="Add Step", command=self.show_add_step_dialog, bootstyle="primary-outline").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        b.Button(auto_steps_controls, text="Clear All Steps", command=self.clear_automation_steps, bootstyle="danger-outline").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        
        # Automation Step List
        self.automation_list_frame = b.Frame(auto_steps_frame)
        self.automation_list_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        b.Label(self.automation_list_frame, text="No sequence selected.", bootstyle="inverse-light").pack(pady=10)
        
        # --- Automation Run Frame ---
        auto_run_frame = b.Labelframe(automation_tab, text="Run Automation", padding=10)
        auto_run_frame.pack(fill=tk.X, pady=5)
        
        # Checkbox list for which automations to run
        self.automation_checklist_frame = b.Frame(auto_run_frame)
        self.automation_checklist_frame.pack(fill=tk.X, pady=5)
        b.Label(self.automation_checklist_frame, text="No sequences created.", bootstyle="inverse-light").pack()

        self.automation_loc_label = b.Label(auto_run_frame, text="No output location set.", wraplength=200)
        self.automation_loc_label.pack(fill=tk.X, pady=2)
        b.Button(auto_run_frame, text="Choose Output Location", command=self.choose_automation_location, bootstyle="secondary").pack(fill=tk.X, pady=2)
        self.automation_run_button = b.Button(auto_run_frame, text="Run Automation", command=self.run_automation, state=tk.DISABLED, bootstyle="success")
        self.automation_run_button.pack(fill=tk.X, pady=2)
        
        self.automation_progress = b.Progressbar(auto_run_frame, mode="determinate")
        self.automation_progress.pack(fill=tk.X, pady=5)
        self.automation_progress.pack_forget() # Hide until needed

        # Status Bar
        self.status_bar = b.Label(self, text="Ready", relief=tk.SUNKEN, anchor='w', padding=5)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(10,0), padx=10)

    # --- UI Update Callbacks ---
    def on_sidebar_canvas_configure(self, event):
        # Update the width of the frame inside the canvas to match the canvas
        self.sidebar_canvas.itemconfig(self.sidebar_frame_window, width=event.width)

    def on_sidebar_configure(self, event):
        # Update the scrollregion
        self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox("all"))

    def on_images_canvas_configure(self, event):
        # Update the width of the frame inside the images list
        self.images_canvas.itemconfig(self.images_canvas_window, width=event.width)

    def on_parts_canvas_configure(self, event):
        canvas = event.widget
        if canvas == self.temp_parts_canvas:
            window_id = self.temp_parts_canvas_window
        elif canvas == self.perm_parts_canvas:
            window_id = self.perm_parts_canvas_window
        else:
            return
        
        canvas_width = event.width
        canvas.itemconfig(window_id, width=canvas_width)
        # When the canvas size changes, re-run the grid update
        # This will recalculate columns and redraw
        # We debounce this slightly by only calling it when width changes
        # A better way would be to store last_width and check
        self.update_saved_parts_grids()

    def on_perm_parts_filter_change(self, *args):
        self.update_saved_parts_grids()


    def on_paste_transform_change(self, value):
        self.scale_label.config(text=f"Scale: {self.paste_scale_var.get():.0%}")
        self.rot_label.config(text=f"Rotation: {int(self.paste_rotation_var.get())}°")
        self.update_paste_transform()
        if self.paste_preview_id:
            self.draw_paste_preview()

    def on_threshold_change(self, value):
        self.thresh_label.config(text=f"Threshold: {self.color_threshold_var.get():.0f}")
        
    def update_brush_strength_label(self, value):
        val = int(float(value))
        label = "Strength"
        if self.current_tool == "paint":
            label = "Opacity"
        elif self.current_tool == "image_brush":
            label = "Strength" # <-- ADDED THIS CASE
        elif self.current_tool == "soften":
            # --- FIX: Ensure minimum radius > 0 ---
            blur_radius = max(0.1, val / 10.0) 
            label = f"Radius: {blur_radius:.1f}"
            self.brush_strength_label.config(text=label)
            return
            
        self.brush_strength_label.config(text=f"{label}: {val}%")

    # --- Keybind Callbacks ---
    def bind_global_keys(self):
        """Bind keys that should work globally."""
        self.bind_all("<Escape>", self.on_escape_key)
        self.bind_all("<Return>", self.on_enter_key) # Use bind_all to fix focus issue
        
        self.bind_all("<Control-z>", self.on_ctrl_z)
        self.bind_all("<Control-y>", self.on_ctrl_y)
        self.bind_all("<Control-c>", self.on_ctrl_c)
        self.bind_all("<Control-s>", self.on_ctrl_s)
        self.bind_all("<Control-x>", self.on_ctrl_x)
        self.bind_all("<Control-r>", self.on_ctrl_r) # Resize
        self.bind_all("<Shift-C>", self.on_shift_c) # Shift + Uppercase C
        
        # --- Tool hotkeys ---
        self.bind_all("<r>", lambda e: self.set_tool_hotkey("rectangle"))
        self.bind_all("<R>", lambda e: self.set_tool_hotkey("rectangle"))
        self.bind_all("<c>", lambda e: self.set_tool_hotkey("circle"))
        self.bind_all("<C>", lambda e: self.set_tool_hotkey("circle"))
        self.bind_all("<l>", lambda e: self.set_tool_hotkey("lasso"))
        self.bind_all("<L>", lambda e: self.set_tool_hotkey("lasso"))
        self.bind_all("<w>", lambda e: self.set_tool_hotkey("wand"))
        self.bind_all("<W>", lambda e: self.set_tool_hotkey("wand"))
        self.bind_all("<p>", lambda e: self.set_tool_hotkey("paint"))
        self.bind_all("<P>", lambda e: self.set_tool_hotkey("paint"))
        self.bind_all("<b>", lambda e: self.set_tool_hotkey("burn"))
        self.bind_all("<B>", lambda e: self.set_tool_hotkey("burn"))
        self.bind_all("<d>", lambda e: self.set_tool_hotkey("dodge"))
        self.bind_all("<D>", lambda e: self.set_tool_hotkey("dodge"))
        self.bind_all("<s>", lambda e: self.set_tool_hotkey("soften"))
        self.bind_all("<S>", lambda e: self.set_tool_hotkey("soften"))
        self.bind_all("<i>", lambda e: self.set_tool_hotkey("image_brush"))
        self.bind_all("<I>", lambda e: self.set_tool_hotkey("image_brush"))
        self.bind_all("<v>", lambda e: self.set_tool_hotkey("paste"))
        self.bind_all("<V>", lambda e: self.set_tool_hotkey("paste"))

        # --- Slider Keybinds ---
        # Bind specific arrow keys and pass event
        self.bind_all("<Up>", self.handle_slider_keybinds)
        self.bind_all("<Down>", self.handle_slider_keybinds)
        self.bind_all("<Left>", self.handle_slider_keybinds)
        self.bind_all("<Right>", self.handle_slider_keybinds)
        # Also bind Shift-modified arrow keys
        self.bind_all("<Shift-Up>", self.handle_slider_keybinds)
        self.bind_all("<Shift-Down>", self.handle_slider_keybinds)
        self.bind_all("<Shift-Left>", self.handle_slider_keybinds)
        self.bind_all("<Shift-Right>", self.handle_slider_keybinds)
    
    
    def on_escape_key(self, event):
        """Called when the Escape key is pressed."""
        self.tool_var.set("None")
        self.set_tool()
        self.update_status("Tool set to None.")
        return "break"

    def on_enter_key(self, event):
        """Called when the Enter key is pressed."""
        
        # Check paste tool first
        if self.current_tool == "paste" and self.paste_preview_id:
            self.finalize_paste()
            return "break" # Explicitly return
            
        # Check brush tools
        if self.current_tool in ["paint", "dodge", "burn", "soften"] and self.brush_layer:
            self.finalize_brushing()
            return "break" # Explicitly return
        return "break" # Also break if no action taken

    def on_ctrl_z(self, event):
        self.undo()
        return "break" # Stop event propagation

    def on_ctrl_y(self, event):
        self.redo()
        return "break" # Stop event propagation

    def on_ctrl_c(self, event):
        # Only fire if a selection is active
        if self.is_selection_active():
            self.copy_selection()
        return "break"

    def on_ctrl_s(self, event):
        # Only fire if a selection is active
        if self.is_selection_active():
            self.save_selection_to_perm()
        return "break" # Prevent browser save dialog

    def on_ctrl_x(self, event):
        # Only fire if a selection is active
        if self.is_selection_active():
            self.cut_selection()
        return "break"

    def on_ctrl_r(self, event):
        # Check if focus is on a text-entry widget
        widget = self.focus_get()
        if isinstance(widget, (tk.Entry, tk.Spinbox, b.Spinbox, b.Combobox)):
             return # Don't fire if user is typing
        self.open_resize_dialog()
        return "break"

    def on_shift_c(self, event):
        # Only fire if a selection is active
        if self.is_selection_active():
            self.crop_selection()
        return "break"
        
    def handle_slider_keybinds(self, event):
        """
        Handles fine-tuning sliders with arrow keys based on context.
        - Brush Tools:
            - Up/Down: Adjust Size
            - Left/Right: Adjust Strength
        - Paste Tools:
            - Shift + Up/Down: Adjust Scale
            - Shift + Left/Right: Adjust Rotation
        """
        tool = self.current_tool
        keysym = event.keysym
        state = event.state
        
        # Check for Shift key
        is_shift_pressed = (state & 0x1) != 0

        # --- Context 1: Brush Tools (Paint, Dodge, Burn, Soften, Image Brush) ---
        if tool in ["paint", "dodge", "burn", "soften", "image_brush"] and not is_shift_pressed:
            delta_size = 0
            delta_strength = 0
            
            if keysym == 'Left': delta_strength = -1
            if keysym == 'Right': delta_strength = 1
            if keysym == 'Down': delta_size = -1
            if keysym == 'Up': delta_size = 1
            
            if delta_size != 0:
                val = self.brush_size_var.get()
                new_val = max(1, min(200, int(val + delta_size)))
                self.brush_size_var.set(new_val)
                if tool == "image_brush":
                    self.brush_size_label.config(text=f"Spacing: {new_val}px")
                else:
                    self.brush_size_label.config(text=f"Size: {new_val}px")
            
            if delta_strength != 0:
                val = self.brush_strength_var.get()
                new_val = max(1, min(100, int(val + delta_strength)))
                self.brush_strength_var.set(new_val)
                self.update_brush_strength_label(new_val) # This now handles image_brush
            
            return "break" # Consume event

        # --- Context 2: Paste or Image Brush Tool (Require Shift) ---
        elif tool in ["paste", "image_brush"] and is_shift_pressed:
            delta_rot = 0
            delta_scale = 0.0
            
            if keysym == 'Left': delta_rot = -1
            if keysym == 'Right': delta_rot = 1
            if keysym == 'Down': delta_scale = -0.01
            if keysym == 'Up': delta_scale = 0.01

            if delta_rot != 0:
                val = self.paste_rotation_var.get()
                new_val = (val + delta_rot) % 360
                self.paste_rotation_var.set(new_val)
                self.on_paste_transform_change(None)
            
            if delta_scale != 0.0:
                val = self.paste_scale_var.get()
                new_val = max(0.2, min(2.0, val + delta_scale))
                self.paste_scale_var.set(new_val)
                self.on_paste_transform_change(None)
            
            return "break" # Consume event
            
    def set_tool_hotkey(self, tool_name):
        """Sets the tool via a hotkey, avoiding inputs."""
        # Check if focus is on a text-entry widget
        widget = self.focus_get()
        if isinstance(widget, (tk.Entry, tk.Spinbox, b.Spinbox, b.Combobox)):
             return # Don't change tool if user is typing
        
        # --- NEW: Auto-select last part on 'V' or 'I' press ---
        if tool_name in ["paste", "image_brush"] and self.selected_part_index is None:
            part_selected = False
            if self.temp_saved_parts:
                last_temp_index = len(self.temp_saved_parts) - 1
                self.select_part(last_temp_index, "temp") # This will set tool to "paste"
                part_selected = True
            elif self.perm_saved_parts:
                # Select the last item in the *filtered* list
                if self.filtered_perm_parts:
                    last_perm_index = len(self.filtered_perm_parts) - 1
                    self.select_part(last_perm_index, "perm") # This will set tool to "paste"
                    part_selected = True
            
            if part_selected:
                # If hotkey was 'I', override the tool back to image_brush
                if tool_name == "image_brush":
                    self.tool_var.set("image_brush")
                    self.set_tool()
                return "break"
        # --- End new logic ---
             
        self.tool_var.set(tool_name)
        self.set_tool()
        return "break"

    # --- Undo/Redo ---
    def get_active_session(self):
        if not self.active_session_id:
            return None
        return self.image_sessions.get(self.active_session_id)

    def update_undo_redo_buttons(self):
        session = self.get_active_session()
        if session:
            self.undo_button.config(state=tk.NORMAL if session["undo_stack"] else tk.DISABLED)
            self.redo_button.config(state=tk.NORMAL if session["redo_stack"] else tk.DISABLED)
        else:
            self.undo_button.config(state=tk.DISABLED)
            self.redo_button.config(state=tk.DISABLED)

    def save_state_for_undo(self):
        session = self.get_active_session()
        if session and session["current"]:
            # Check if current state is different from last undo state
            if not session["undo_stack"] or session["current"] != session["undo_stack"][-1]:
                session["undo_stack"].append(session["current"].copy())
                
                if len(session["undo_stack"]) > self.max_undo_states:
                    session["undo_stack"].pop(0)
                    
                session["redo_stack"].clear()
                self.update_undo_redo_buttons()
                
                # Set edited flag and update thumbnail
                if not session["is_edited"]:
                    session["is_edited"] = True
                    self.update_image_thumbnails()

    def undo(self):
        session = self.get_active_session()
        if session and session["undo_stack"]:
            session["redo_stack"].append(session["current"].copy())
            session["current"] = session["undo_stack"].pop()
            
            self.image = session["current"] # Update main image var
            self.update_canvas()
            self.update_undo_redo_buttons()
            self.update_status("Undo complete.")

    def redo(self):
        session = self.get_active_session()
        if session and session["redo_stack"]:
            # *** REDO FIX: Push current state to UNDO stack ***
            session["undo_stack"].append(session["current"].copy())
            # *** REDO FIX: Pop new state from REDO stack ***
            session["current"] = session["redo_stack"].pop()
            
            self.image = session["current"] # Update main image var
            self.update_canvas()
            self.update_undo_redo_buttons()
            self.update_status("Redo complete.")

    # --- File I/O & Part Persistence ---
    def open_image(self):
        self.cancel_brushing()
        self.clear_paste_preview()
        
        if len(self.image_sessions) >= MAX_IMAGES:
            messagebox.showwarning("Max Images Reached", f"You can only open up to {MAX_IMAGES} images at a time.")
            return

        try:
            filepaths = filedialog.askopenfilenames(
                title="Open Image(s)",
                filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.gif")]
            )
            if not filepaths:
                return

            opened_count = 0
            first_session_id = None
            
            for filepath in filepaths:
                if len(self.image_sessions) >= MAX_IMAGES:
                    messagebox.showwarning("Max Images Reached", f"Reached {MAX_IMAGES} images. Some files were not opened.")
                    break
                
                original_image = Image.open(filepath).convert("RGBA")
                
                self.image_id_counter += 1
                session_id = f"img_{self.image_id_counter}"
                filename = os.path.basename(filepath)
                
                new_session = {
                    "id": session_id,
                    "original": original_image,
                    "current": original_image.copy(),
                    "undo_stack": [original_image.copy()], # Start with one state
                    "redo_stack": [],
                    "is_edited": False,
                    "filename": filename
                }
                
                self.image_sessions[session_id] = new_session
                
                if opened_count == 0:
                    first_session_id = session_id
                    
                opened_count += 1
            
            if first_session_id:
                self.active_session_id = first_session_id
                session = self.image_sessions[first_session_id]
                self.image = session["current"]
                self.original_image = session["original"]
                
                # Force canvas update
                self.update_idletasks()  # Ensure canvas is ready
                self.zoom_fit_screen()
                
            self.update_image_thumbnails()
            self.update_undo_redo_buttons() # Update for new session
            self.save_all_button.config(state=tk.NORMAL)
            self.update_status(f"Loaded {opened_count} image(s).")
            self.canvas.focus_set() # <-- FIX: Move focus to canvas
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open image: {e}")
            self.update_status("Error opening image.")

    def save_all_images(self):
        self.finalize_brushing(show_update=False)
        self.finalize_paste(show_update=False)
        
        edited_sessions = [s for s in self.image_sessions.values()]
        if not edited_sessions:
            messagebox.showinfo("No Changes", "No images have been edited.")
            return
        try:
            directory = filedialog.askdirectory(title="Select Folder to Save All Edited Images")
            if not directory:
                return
            
            # Generate timestamp
            timestamp = datetime.now().strftime("%Y-%m-%d_%I-%M%p")
            
            for session in edited_sessions:
                # Split filename and extension
                base, ext = os.path.splitext(session["filename"])
                
                # Ensure we save as PNG if it wasn't jpg/jpeg
                if ext.lower() not in [".jpg", ".jpeg"]:
                    ext = ".png"
                
                # Add timestamp to filename
                new_filename = f"{base}_{timestamp}{ext}"
                save_path = os.path.join(directory, new_filename)
                
                save_img = session["current"]
                if save_path.lower().endswith(".jpg") or save_path.lower().endswith(".jpeg"):
                    if save_img.mode == 'RGBA':
                        save_img = save_img.convert('RGB')
                
                save_img.save(save_path)
                
                # Reset edited state
                session["is_edited"] = False
            
            self.update_image_thumbnails()
            self.update_status(f"Saved {len(edited_sessions)} edited images to {directory}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save images: {e}")
            self.update_status("Error saving images.")

    def reset_image(self):
        session = self.get_active_session()
        if not session: return

        self.save_state_for_undo()
        self.cancel_brushing()
        self.clear_paste_preview()
        
        session["current"] = session["original"].copy()
        self.image = session["current"] # Update main image var
        
        self.zoom_fit_screen()
        self.clear_selection()
        self.update_status("Image reset to original.")

    # --- New Session Management ---
    def close_image_session(self, session_id):
        if session_id not in self.image_sessions:
            return
            
        # Remove the session
        del self.image_sessions[session_id]
        
        if self.active_session_id == session_id:
            # If we closed the active image, find a new one
            if self.image_sessions:
                # Make the first available image active
                new_active_id = list(self.image_sessions.keys())[0]
                self.switch_image_session(new_active_id)
            else:
                # No images left
                self.active_session_id = None
                self.image = None
                self.original_image = None
                self.update_canvas()
                self.update_undo_redo_buttons()
                self.update_status("All images closed.")
                self.save_all_button.config(state=tk.DISABLED)
        
        self.update_image_thumbnails()

    def close_all_images(self):
        if not self.image_sessions:
            return
            
        if not messagebox.askyesno("Close All?", "Are you sure you want to close all images? Unsaved edits will be lost."):
            return
            
        self.active_session_id = None
        self.image = None
        self.original_image = None
        self.image_sessions.clear()
        self.image_id_counter = 0
        
        self.update_canvas()
        self.update_image_thumbnails()
        self.update_undo_redo_buttons()
        self.save_all_button.config(state=tk.DISABLED)
        self.update_status("All images closed.")

    def switch_image_session(self, session_id):
        if not session_id or session_id not in self.image_sessions:
            return
        
        if self.active_session_id == session_id:
            return
            
        # --- IMPORTANT: Finalize any pending actions ---
        self.finalize_brushing(show_update=False)
        self.finalize_paste(show_update=False)
        # ---
        
        self.active_session_id = session_id
        session = self.get_active_session()
        
        # Load session data into main app
        self.image = session["current"]
        self.original_image = session["original"]
        
        self.zoom_fit_screen()
        self.clear_selection()
        self.update_undo_redo_buttons()
        self.update_image_thumbnails() # To update selection highlight
        self.update_status(f"Switched to {session['filename']}.")

    # --- NEW: Rename Session ---
    def rename_image_session(self, session_id):
        if session_id not in self.image_sessions:
            return
        
        session = self.image_sessions[session_id]
        old_name = session["filename"]
        
        new_name = Querybox.get_string(f"Rename '{old_name}':", title="Rename Image", initialvalue=old_name)
        
        if new_name:
            session["filename"] = new_name
            session["is_edited"] = True # Mark as edited
            self.update_image_thumbnails()
            if session_id == self.active_session_id:
                self.update_status(f"Renamed active image to {new_name}.")

    # --- NEW: Duplicate Session ---
    def duplicate_image_session(self, session_id):
        if session_id not in self.image_sessions:
            return
            
        if len(self.image_sessions) >= MAX_IMAGES:
            messagebox.showwarning("Max Images Reached", f"You can only open up to {MAX_IMAGES} images at a time.")
            return

        original_session = self.image_sessions[session_id]
        
        default_name = f"copy_{original_session['filename']}"
        new_name = Querybox.get_string("Enter name for duplicate:", title="Duplicate Image", initialvalue=default_name)
        
        if not new_name:
            return
            
        self.image_id_counter += 1
        new_session_id = f"img_{self.image_id_counter}"
        
        # Deep copy the session data
        new_session = {
            "id": new_session_id,
            "original": original_session["original"].copy(),
            "current": original_session["current"].copy(),
            "undo_stack": [s.copy() for s in original_session["undo_stack"]],
            "redo_stack": [s.copy() for s in original_session["redo_stack"]],
            "is_edited": True, # Mark as edited since it's a new "original"
            "filename": new_name
        }
        
        self.image_sessions[new_session_id] = new_session
        self.update_image_thumbnails()
        self.switch_image_session(new_session_id) # Switch to the new copy
        self.update_status(f"Duplicated image to '{new_name}'.")


    def update_image_thumbnails(self):
        for widget in self.images_list_frame.winfo_children():
            widget.destroy()
        
        self.image_tk_refs = [] # Clear old refs
        
        for session_id, session in self.image_sessions.items():
            thumb = session["current"].copy()
            thumb.thumbnail((100, 100))
            thumb_tk = ImageTk.PhotoImage(thumb)
            self.image_tk_refs.append(thumb_tk)
            
            # Determine style
            style = "primary" if session_id == self.active_session_id else "light"
            
            thumb_frame = b.Frame(self.images_list_frame, padding=5)
            
            # --- Frame for the image button ---
            btn_frame = b.Frame(thumb_frame)
            btn = b.Button(btn_frame, image=thumb_tk, bootstyle=style,
                           command=lambda s_id=session_id: self.switch_image_session(s_id))
            btn.pack(side=tk.LEFT, fill=tk.X, expand=True)
            btn_frame.pack(fill=tk.X)
            
            # --- NEW: Icon bar for actions ---
            icon_bar = b.Frame(thumb_frame)
            icon_bar.pack(fill=tk.X, pady=(2,0))

            # Duplicate Button
            dup_btn = b.Button(icon_bar, text="❐", width=2, bootstyle="info-outline",
                               command=lambda s_id=session_id: self.duplicate_image_session(s_id))
            dup_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
            
            # Rename Button
            ren_btn = b.Button(icon_bar, text="✎", width=2, bootstyle="info-outline",
                               command=lambda s_id=session_id: self.rename_image_session(s_id))
            ren_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

            # Close Button
            close_btn = b.Button(icon_bar, text="X", width=2, bootstyle="danger-outline",
                                 command=lambda s_id=session_id: self.close_image_session(s_id))
            close_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
            
            # Add filename label
            filename = session["filename"]
            if len(filename) > 20:
                filename = filename[:17] + "..."
            
            edited_text = " (edited)" if session["is_edited"] else ""
            
            label = b.Label(thumb_frame, text=f"{filename}{edited_text}", wraplength=120, justify=tk.CENTER)
            label.pack(fill=tk.X)
            
            thumb_frame.pack(fill=tk.X, pady=5)
            
        self.images_canvas.configure(scrollregion=self.images_canvas.bbox("all"))

    # --- Canvas & Image Display (Zoom/Pan Logic) ---
    def update_canvas(self):
        session = self.get_active_session()
        if not session:
            if self.image_on_canvas:
                self.canvas.delete(self.image_on_canvas)
            return

        if self.image_on_canvas:
            self.canvas.delete(self.image_on_canvas)

        image_to_display = session["current"]
        if self.brush_preview_image: # If we are in brush mode
            image_to_display = self.brush_preview_image
        
        self.image = image_to_display # Ensure self.image is current
        
        zoomed_width = int(image_to_display.width * self.zoom_level)
        zoomed_height = int(image_to_display.height * self.zoom_level)
        
        if zoomed_width < 1 or zoomed_height < 1:
            return

        resize_algo = Image.LANCZOS if self.zoom_level < 1.0 else Image.NEAREST
        self.display_image = image_to_display.resize((zoomed_width, zoomed_height), resize_algo)
        
        self.image_tk = ImageTk.PhotoImage(self.display_image)
        self.image_on_canvas = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.image_tk)
        self.canvas.config(scrollregion=(0, 0, zoomed_width, zoomed_height))
        
        self.draw_selection_visual()
        self.draw_paste_preview()

    
    # --- Canvas to Image Coordinate Conversion ---
    def canvas_to_image_coords(self, canvas_x, canvas_y):
        session = self.get_active_session()
        if not session: return None, None
            
        abs_canvas_x = self.canvas.canvasx(canvas_x)
        abs_canvas_y = self.canvas.canvasy(canvas_y)
        
        img_x = int(abs_canvas_x / self.zoom_level)
        img_y = int(abs_canvas_y / self.zoom_level)
        
        img_x = max(0, min(img_x, session["current"].width - 1))
        img_y = max(0, min(img_y, session["current"].height - 1))
        
        return img_x, img_y

    def image_to_canvas_coords(self, img_x, img_y):
        session = self.get_active_session()
        if not session: return None, None

        canvas_x = img_x * self.zoom_level
        canvas_y = img_y * self.zoom_level
        
        return canvas_x, canvas_y

    # --- Tool & Event Handling ---
    def set_picker_tool(self, target):
        """Sets the tool to a specific color picker."""
        self.cancel_brushing()
        self.clear_paste_preview()
        self.tool_var.set("None")
        self.current_tool = f"colorpick_{target}"
        self.canvas.config(cursor="crosshair")
        self.update_status(f"Click on image to pick '{target}' color...")
        
        self.paste_controls_frame.pack_forget()
        self.brush_controls_frame.pack_forget()
        self.done_pasting_button.pack_forget()
        self.done_brushing_button.pack_forget()

    def set_tool(self):
        # FIX: Check if self.current_tool is None
        is_brush_tool = self.current_tool and self.current_tool in ["paint", "dodge", "burn", "soften"]
        is_paste_tool = self.current_tool == "paste"
        is_picker_tool = self.current_tool and self.current_tool.startswith("colorpick_")
        is_image_brush_tool = self.current_tool == "image_brush"
        is_wand_tool = self.current_tool == "wand"

        new_tool = self.tool_var.get()
        new_is_brush = new_tool in ["paint", "dodge", "burn", "soften"]
        new_is_paste = new_tool == "paste"
        new_is_image_brush = new_tool == "image_brush"
        new_is_wand = new_tool == "wand"


        # --- Cancel logic ---
        
        # --- NEW FIX: Check if we are switching *away* from a part-using tool ---
        was_part_tool = is_paste_tool or is_image_brush_tool
        is_part_tool = new_is_paste or new_is_image_brush
        
        if was_part_tool and not is_part_tool:
            self.clear_paste_preview()     # This removes the "ghost" preview
            self.select_part(None, None) # This deselects the part and removes the highlight
        # --- END FIX ---
            
        if is_brush_tool and not new_is_brush:
            self.cancel_brushing() # CANCEL
        if (is_picker_tool or is_wand_tool):
             self.update_status("Tool deselected.")
        # --- End Cancel ---

        self.current_tool = new_tool
        self.clear_selection()

        self.paste_controls_frame.pack_forget()
        self.brush_controls_frame.pack_forget()
        self.done_pasting_button.pack_forget()
        self.done_brushing_button.pack_forget()

        if self.current_tool == "None":
            self.canvas.config(cursor="")
            self.update_status("Tool: None")
        elif new_is_paste:
            self.canvas.config(cursor="tcross")
            self.update_status("Tool: Paste. Select a part, then click/drag on image.")
            self.paste_controls_frame.pack(fill=tk.X, pady=5, padx=5, before=self.actions_frame)
            # Show "Done Pasting" button ONLY for paste
            if self.current_tool == "paste":
                self.done_pasting_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
            self.canvas.focus_set() # <--- PASTE/ENTER FIX
        elif new_is_brush:
            self.canvas.config(cursor="crosshair") 
            self.brush_controls_frame.pack(fill=tk.X, pady=5, padx=5, before=self.actions_frame)
            # Show "Done Brushing" button
            self.done_brushing_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
            self.init_brush_layer() 
            
            if self.current_tool == "paint":
                self.brush_strength_label.config(text=f"Opacity: {self.brush_strength_var.get()}%")
                self.paint_color_frame.pack(fill=tk.X, pady=5)
                self.update_status("Tool: Paint. Click and drag to paint.")
            else:
                self.paint_color_frame.pack_forget() 
                if self.current_tool == "burn":
                    self.brush_strength_label.config(text=f"Strength: {self.brush_strength_var.get()}%")
                    self.update_status("Tool: Burn. Click and drag to darken.")
                elif self.current_tool == "dodge":
                    self.brush_strength_label.config(text=f"Strength: {self.brush_strength_var.get()}%")
                    self.update_status("Tool: Dodge. Click and drag to lighten.")
                elif self.current_tool == "soften":
                    # --- FIX: Ensure minimum radius > 0 ---
                    blur_radius = max(0.1, self.brush_strength_var.get() / 10.0)
                    self.brush_strength_label.config(text=f"Radius: {blur_radius:.1f}")
                    self.update_status("Tool: Soften. Click and drag to blur.")
        elif new_is_image_brush:
            self.canvas.config(cursor="crosshair") 
            self.paste_controls_frame.pack(fill=tk.X, pady=5, padx=5, before=self.actions_frame)
            self.brush_controls_frame.pack(fill=tk.X, pady=5, padx=5, before=self.actions_frame)
            self.paint_color_frame.pack_forget() 
            self.brush_size_label.config(text=f"Spacing: {self.brush_size_var.get()}px")
            self.brush_strength_label.config(text=f"Strength: {self.brush_strength_var.get()}%")
            self.update_status("Tool: Image Brush. Select part, adjust, and drag to stamp.")
            self.done_pasting_button.pack_forget() # <-- HIDE "Done" button
        elif new_is_wand:
            self.canvas.config(cursor="crosshair") 
            self.update_status(f"Tool: Magic Wand. Uses 'Threshold' from Color Replacement.")
        else:
            self.canvas.config(cursor="crosshair")
            self.update_status(f"Tool: {self.current_tool}")

    def bind_canvas_events(self):
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        
        self.canvas.bind("<MouseWheel>", self.on_mouse_scroll)
        self.canvas.bind("<Button-4>", self.on_mouse_scroll) # Linux scroll
        self.canvas.bind("<Button-5>", self.on_mouse_scroll) # Linux scroll

    def on_mouse_down(self, event):
        session = self.get_active_session()
        if not session: return
            
        img_x, img_y = self.canvas_to_image_coords(event.x, event.y)
        if img_x is None: return

        is_color_pick = self.current_tool and self.current_tool.startswith("colorpick_")
        
        if not is_color_pick:
            self.clear_selection()
            
        if not self.current_tool == "paste":
            self.clear_paste_preview()
        if not self.current_tool in ["paint", "dodge", "burn", "soften"]:
            self.cancel_brushing()
        
        if self.current_tool == "colorpick_from":
            self.pick_color_at(img_x, img_y, "from")
            self.tool_var.set("None"); self.set_tool()
        elif self.current_tool == "colorpick_to":
            self.pick_color_at(img_x, img_y, "to")
            self.tool_var.set("None"); self.set_tool()
        elif self.current_tool == "colorpick_paint":
            self.pick_color_at(img_x, img_y, "paint")
            self.tool_var.set("None"); self.set_tool()
        elif self.current_tool == "paste":
            self.update_paste_transform() 
            if self.current_paste_img_original:
                self.current_paste_pos = (img_x - self.current_paste_img_transformed.width // 2, 
                                          img_y - self.current_paste_img_transformed.height // 2)
                self.draw_paste_preview()
            else:
                self.update_status("Select a part from 'Saved Parts' first.")
        elif self.current_tool in ["rectangle", "circle"]:
            self.selection_data = {"type": self.current_tool, "start": (img_x, img_y), "end": (img_x, img_y)}
        elif self.current_tool == "lasso":
            self.selection_data = {"type": "lasso", "points": [(img_x, img_y)]}
        elif self.current_tool in ["paint", "dodge", "burn", "soften"]:
            self.init_brush_layer()
            self.brush_stroke_points = [(img_x, img_y)]
            self.draw_brush_preview_line(img_x, img_y, img_x, img_y)
        elif self.current_tool == "image_brush":
            self.save_state_for_undo()
            self.update_paste_transform()
            self.apply_image_stamp(img_x, img_y)
            self.last_brush_point = (img_x, img_y)
            self.update_canvas()
        elif self.current_tool == "wand":
            self.run_magic_wand(img_x, img_y)


    def on_mouse_move(self, event):
        session = self.get_active_session()
        if not session: return
            
        img_x, img_y = self.canvas_to_image_coords(event.x, event.y)
        if img_x is None: return

        if self.current_tool == "paste" and self.paste_preview_id:
            self.update_paste_transform() 
            self.current_paste_pos = (img_x - self.current_paste_img_transformed.width // 2, 
                                      img_y - self.current_paste_img_transformed.height // 2)
            self.draw_paste_preview()
        elif self.current_tool in ["rectangle", "circle"] and "start" in self.selection_data:
            self.selection_data["end"] = (img_x, img_y)
            self.draw_selection_visual()
        elif self.current_tool == "lasso" and "points" in self.selection_data:
            self.selection_data["points"].append((img_x, img_y))
            self.draw_selection_visual() 
        elif self.current_tool in ["paint", "dodge", "burn", "soften"] and self.brush_stroke_points:
            last_x, last_y = self.brush_stroke_points[-1]
            self.brush_stroke_points.append((img_x, img_y))
            self.draw_brush_preview_line(last_x, last_y, img_x, img_y)
        elif self.current_tool == "image_brush" and self.last_brush_point:
            last_x, last_y = self.last_brush_point
            self.interpolate_and_stamp(last_x, last_y, img_x, img_y)
            self.last_brush_point = (img_x, img_y)
            self.update_canvas()


    def on_mouse_up(self, event):
        session = self.get_active_session()
        if not session: return
        
        for line in self.brush_preview_lines:
            self.canvas.delete(line)
        self.brush_preview_lines = []

        if self.current_tool == "paste":
            if self.paste_preview_id:
                self.update_status("Part positioned. Drag, press Enter, or click 'Done Pasting'.")
            return 

        if self.current_tool in ["paint", "dodge", "burn", "soften"]:
            if self.brush_stroke_points:
                self.apply_brush_stroke()
                self.update_status("Drag to add to stroke, press Enter, or click 'Done Brushing'.")
            self.brush_stroke_points = []
            return
            
        if self.current_tool == "image_brush":
            self.last_brush_point = None
            self.update_status("Image stamp applied.")
            session["is_edited"] = True # Mark as edited
            self.update_image_thumbnails()
            return

        if self.current_tool in ["rectangle", "circle", "lasso"]:
            if not self.selection_data or ("start" not in self.selection_data and "points" not in self.selection_data):
                self.clear_selection()
                return

            self.update_status("Selection created.")
            # Finalize selection data
            if self.current_tool == "rectangle":
                x0, y0 = self.selection_data["start"]
                x1, y1 = self.selection_data["end"]
                self.selection_data["box"] = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            elif self.current_tool == "circle":
                x0, y0 = self.selection_data["start"]
                x1, y1 = self.selection_data["end"]
                cx, cy = x0, y0
                radius = int(((x1 - x0)**2 + (y1 - y0)**2)**0.5)
                self.selection_data["center"] = (cx, cy)
                self.selection_data["radius"] = radius
                self.selection_data["box"] = (cx - radius, cy - radius, cx + radius, cy + radius)
            elif self.current_tool == "lasso":
                points = self.selection_data["points"]
                if len(points) > 1:
                    min_x = min(p[0] for p in points)
                    min_y = min(p[1] for p in points)
                    max_x = max(p[0] for p in points)
                    max_y = max(p[1] for p in points)
                    self.selection_data["box"] = (min_x, min_y, max_x, max_y)
                else:
                    self.clear_selection()
    
    # --- Zoom Methods ---
    def on_mouse_scroll(self, event):
        if not self.get_active_session(): return

        factor = 0
        if event.num == 4 or event.delta > 0: # Linux scroll up / Windows scroll up
            factor = 1.25
        elif event.num == 5 or event.delta < 0: # Linux scroll down / Windows scroll down
            factor = 0.8
        
        if factor:
            self.zoom_at_cursor(event.x, event.y, factor)

    def zoom_at_cursor(self, x, y, factor):
        session = self.get_active_session()
        if not session: return

        img_x, img_y = self.canvas_to_image_coords(x, y)
        new_zoom = self.zoom_level * factor
        new_zoom = max(self.min_zoom, min(new_zoom, self.max_zoom))
        
        if new_zoom == self.zoom_level:
            return
            
        self.zoom_level = new_zoom
        self.update_canvas()
        
        new_canvas_x, new_canvas_y = self.image_to_canvas_coords(img_x, img_y)
        zoomed_width = int(session["current"].width * self.zoom_level)
        zoomed_height = int(session["current"].height * self.zoom_level)

        new_scroll_x = (new_canvas_x - x) / zoomed_width if zoomed_width > 0 else 0
        new_scroll_y = (new_canvas_y - y) / zoomed_height if zoomed_height > 0 else 0
        
        self.canvas.xview_moveto(new_scroll_x)
        self.canvas.yview_moveto(new_scroll_y)
        self.update_status(f"Zoom: {self.zoom_level:.1%}")

    def zoom_reset(self):
        session = self.get_active_session()
        if not session: return
        
        x = self.canvas.winfo_width() / 2
        y = self.canvas.winfo_height() / 2
        img_x, img_y = self.canvas_to_image_coords(x, y) 

        self.zoom_level = 1.0
        self.update_canvas()
        
        new_canvas_x, new_canvas_y = self.image_to_canvas_coords(img_x, img_y)
        zoomed_width = int(session["current"].width * self.zoom_level)
        zoomed_height = int(session["current"].height * self.zoom_level)
        
        if zoomed_width > 0 and zoomed_height > 0:
            self.canvas.xview_moveto((new_canvas_x - x) / zoomed_width)
            self.canvas.yview_moveto((new_canvas_y - y) / zoomed_height)
        self.update_status(f"Zoom: {self.zoom_level:.1%}")

    def zoom_fit_screen(self):
        session = self.get_active_session()
        if not session: return
        
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        
        if canvas_width < 10 or canvas_height < 10:
             self.after(100, self.zoom_fit_screen)
             return

        img_width, img_height = session["current"].size
        w_ratio = canvas_width / img_width if img_width > 0 else 1
        h_ratio = canvas_height / img_height if img_height > 0 else 1
        
        self.zoom_level = min(w_ratio, h_ratio)
        
        self.update_canvas()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.update_status(f"Zoom: {self.zoom_level:.1%}")

    # --- Selection/Guide Drawing (Updated for Zoom) ---
    def draw_selection_visual(self):
        self.clear_selection_visual() # Clear any old visual
            
        if not self.selection_data or not self.get_active_session():
            return
            
        tool = self.selection_data.get("type")
        ACCENT_COLOR = self.style.colors.primary
        
        try:
            if tool == "rectangle" and "start" in self.selection_data:
                x0_img, y0_img = self.selection_data["start"]
                x1_img, y1_img = self.selection_data["end"]
                x0_c, y0_c = self.image_to_canvas_coords(x0_img, y0_img)
                x1_c, y1_c = self.image_to_canvas_coords(x1_img, y1_img)
                if x0_c is None: return
                self.selection_visual = self.canvas.create_rectangle(x0_c, y0_c, x1_c, y1_c, outline=ACCENT_COLOR, dash=(5, 5), width=2)
                
            elif tool == "circle" and "start" in self.selection_data:
                x0_img, y0_img = self.selection_data["start"]
                x1_img, y1_img = self.selection_data["end"] 
                radius = int(((x1_img - x0_img)**2 + (y1_img - y0_img)**2)**0.5)
                
                x0_c, y0_c = self.image_to_canvas_coords(x0_img - radius, y0_img - radius)
                x1_c, y1_c = self.image_to_canvas_coords(x0_img + radius, y0_img + radius)
                if x0_c is None: return
                self.selection_visual = self.canvas.create_oval(x0_c, y0_c, x1_c, y1_c, outline=ACCENT_COLOR, dash=(5, 5), width=2)
                
            elif tool == "lasso" and "points" in self.selection_data:
                points_img = self.selection_data["points"]
                if len(points_img) < 2:
                    return
                points_canvas = []
                for x_img, y_img in points_img:
                    x_c, y_c = self.image_to_canvas_coords(x_img, y_img)
                    if x_c is None: return
                    points_canvas.extend([x_c, y_c])
                    
                self.selection_visual = self.canvas.create_line(points_canvas, fill=ACCENT_COLOR, dash=(5, 5), width=2)
            
            elif tool == "wand":
                self.draw_wand_visual(self.selection_data["mask"])

        except Exception as e:
            print(f"Error drawing selection: {e}")

    def draw_wand_visual(self, mask):
        """Draws the semi-transparent overlay for magic wand."""
        self.clear_selection_visual()
        session = self.get_active_session()
        if not session: return
        
        try:
            # Get the theme's primary color and make it semi-transparent
            rgb_hex = self.style.colors.primary.lstrip('#')
            rgb = tuple(int(rgb_hex[i:i+2], 16) for i in (0, 2, 4))
            selection_color = rgb + (100,) # Add 100 for alpha
            
            visual_mask_img = Image.new("RGBA", session["current"].size, (0, 0, 0, 0))
            visual_mask_img.paste(selection_color, (0,0), mask=mask)
            
            # Scale it to the current zoom level
            zoomed_width = int(visual_mask_img.width * self.zoom_level)
            zoomed_height = int(visual_mask_img.height * self.zoom_level)
            
            if zoomed_width < 1 or zoomed_height < 1:
                return

            resize_algo = Image.LANCZOS if self.zoom_level < 1.0 else Image.NEAREST
            display_mask = visual_mask_img.resize((zoomed_width, zoomed_height), resize_algo)

            self.selection_visual_tk = ImageTk.PhotoImage(display_mask)
            self.selection_visual = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.selection_visual_tk)
        
        except Exception as e:
            print(f"Error drawing wand visual: {e}")

    def clear_selection_visual(self):
        """Clears all selection visuals (lines, ovals, or overlay)."""
        if self.selection_visual:
            self.canvas.delete(self.selection_visual)
        self.selection_visual = None
        self.selection_visual_tk = None # Clear ref

    def clear_selection(self):
        self.clear_selection_visual()
        self.selection_data = {}
        
        for line in self.brush_preview_lines:
            self.canvas.delete(line)
        self.brush_preview_lines = []
        
        # Do not clear paste preview, as set_tool handles this
        # self.clear_paste_preview()

    # --- Image Operations ---
    def apply_grayscale(self):
        session = self.get_active_session()
        if not session: return
        self.save_state_for_undo()
        self.cancel_brushing()
        self.clear_paste_preview()
        
        session["current"] = ImageOps.grayscale(session["current"]).convert("RGBA")
        self.image = session["current"]
        self.update_canvas()
        self.update_status("Grayscale applied.")

    def rotate_image(self, degrees):
        session = self.get_active_session()
        if not session: return
        self.save_state_for_undo()
        self.cancel_brushing()
        self.clear_paste_preview()
        
        # Note: We rotate both current and original so reset is correct
        session["original"] = session["original"].rotate(degrees, expand=True)
        session["current"] = session["current"].rotate(degrees, expand=True)
        self.image = session["current"]
        
        self.zoom_fit_screen() 
        self.update_status(f"Rotated {degrees}°.")

    def is_selection_active(self):
        """Helper to check if a valid selection is ready."""
        if not self.selection_data:
            return False
        # Wand selection
        if self.selection_data.get("type") == "wand" and self.selection_data.get("mask"):
            return True
        # Other selections (rect, circle, lasso)
        if self.selection_data.get("box"):
            return True
        return False

    def create_selection_mask(self):
        session = self.get_active_session()
        if not session: return None, None
        
        self.cancel_brushing()
        self.clear_paste_preview()
        
        # --- NEW: Check for wand selection first ---
        if self.selection_data.get("type") == "wand":
            if self.selection_data.get("mask") and self.selection_data.get("box"):
                return self.selection_data["mask"].copy(), self.selection_data["box"]
            else:
                return None, None # Invalid wand selection
        # ---
            
        if not self.selection_data or ("box" not in self.selection_data and "points" not in self.selection_data):
            self.update_status("Please make a selection first.")
            return None, None
            
        if "box" not in self.selection_data:
            if "start" not in self.selection_data and "points" not in self.selection_data:
                 return None, None
            self.on_mouse_up(None) # Force finalize selection
            if "box" not in self.selection_data:
                 return None, None

        mask = Image.new("1", session["current"].size, 0)
        draw = ImageDraw.Draw(mask)
        
        tool = self.selection_data["type"]
        box = self.selection_data["box"]

        if tool == "rectangle":
            draw.rectangle(box, fill=1)
        elif tool == "circle":
            draw.ellipse(box, fill=1)
        elif tool == "lasso":
            draw.polygon(self.selection_data["points"], fill=1)
            
        return mask, box

    def crop_selection(self):
        session = self.get_active_session()
        if not session: return
        
        mask, box = self.create_selection_mask() 
        if not mask:
            self.update_status("No selection to crop.")
            return
        
        self.save_state_for_undo()
            
        if self.selection_data.get("type") != "rectangle":
            cropped_part = session["current"].crop(box)
            mask_cropped = mask.crop(box)
            new_img = Image.new("RGBA", cropped_part.size, (0,0,0,0))
            new_img.paste(cropped_part, (0,0), mask=mask_cropped)
            session["current"] = new_img
        else:
            session["current"] = session["current"].crop(box)
        
        session["original"] = session["current"].copy() 
        self.image = session["current"]
        self.zoom_fit_screen() 
        self.update_status("Image cropped.")

    def copy_selection(self):
        session = self.get_active_session()
        if not session: return
        
        mask, box = self.create_selection_mask() 
        if not mask:
            self.update_status("No selection to copy.")
            return

        cropped_part = session["current"].crop(box)
        mask_cropped = mask.crop(box)
        new_part = Image.new("RGBA", cropped_part.size, (0,0,0,0))
        new_part.paste(cropped_part, (0,0), mask=mask_cropped)
        
        self.temp_saved_parts.append(new_part)
        self.update_saved_parts_grids()
        self.update_status("Selection copied to Temporary Parts.")

    def cut_selection(self):
        session = self.get_active_session()
        if not session: return
        
        mask, box = self.create_selection_mask() 
        if not mask:
            self.update_status("No selection to cut.")
            return
        
        self.save_state_for_undo()
        self.copy_selection() # This now copies to temp
        
        cut_bg_color = (255, 255, 255, 255) # Default to white
        bg = Image.new("RGBA", session["current"].size, cut_bg_color)
        session["current"].paste(bg, (0,0), mask=mask)
        self.image = session["current"]
        self.update_canvas()
        self.update_status("Selection cut.")
        
    def save_selection_to_perm(self):
        """New function to save selection directly to permanent parts."""
        session = self.get_active_session()
        if not session: return
        
        mask, box = self.create_selection_mask() 
        if not mask:
            self.update_status("No selection to save.")
            return

        cropped_part = session["current"].crop(box)
        mask_cropped = mask.crop(box)
        new_part = Image.new("RGBA", cropped_part.size, (0,0,0,0))
        new_part.paste(cropped_part, (0,0), mask=mask_cropped)
        
        name = Querybox.get_string("Enter a name for this part:", title="Save Part")
        if not name:
            self.update_status("Save cancelled.")
            return

        self.perm_saved_parts.append({"name": name, "image": new_part})
        self.save_permanent_parts() # This saves
        
        # Refresh filter
        self.on_perm_parts_filter_change()
        self.update_status("Selection saved to Permanent Parts.")

    # --- Brush Tools ---
    def init_brush_layer(self):
        """Creates a new transparent brush layer if one doesn't exist."""
        session = self.get_active_session()
        if session and self.brush_layer is None:
            self.brush_layer = Image.new("RGBA", session["current"].size, (0, 0, 0, 0))
            self.brush_preview_image = Image.alpha_composite(session["current"], self.brush_layer)
            self.done_brushing_button.config(state=tk.NORMAL)
            self.done_brushing_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM) # Show button

    def cancel_brushing(self):
        """Cancels the current brush stroke."""
        if not self.brush_layer:
            return

        self.brush_layer = None
        self.brush_preview_image = None
        self.done_brushing_button.pack_forget() # Hide button
        self.update_canvas() # Revert to the original self.image
        self.update_status("Brush stroke cancelled.")


    def finalize_brushing(self, show_update=True):
        """Merges the brush layer onto the main image."""
        session = self.get_active_session()
        if not session or not self.brush_layer:
            self.done_brushing_button.pack_forget()
            return

        self.save_state_for_undo() # Save state before applying
        session["current"] = self.brush_preview_image.copy() 
        self.image = session["current"]
        self.brush_layer = None
        self.brush_preview_image = None
        self.done_brushing_button.pack_forget() # Hide button
        
        if show_update:
            self.update_status("Brush stroke applied.")
        
        self.update_canvas()

    def draw_brush_preview_line(self, from_x, from_y, to_x, to_y):
        c_from_x, c_from_y = self.image_to_canvas_coords(from_x, from_y)
        c_to_x, c_to_y = self.image_to_canvas_coords(to_x, to_y)
        
        if c_from_x is None or c_to_x is None:
            return

        ACCENT_COLOR = self.style.colors.primary
        line_id = self.canvas.create_line(c_from_x, c_from_y, c_to_x, c_to_y, fill=ACCENT_COLOR, width=2)
        self.brush_preview_lines.append(line_id)

    def apply_brush_stroke(self):
        """Applies the completed brush stroke to the PIL brush_layer."""
        session = self.get_active_session()
        if not session or len(self.brush_stroke_points) < 1 or self.brush_layer is None:
            return

        size = self.brush_size_var.get()
        tool = self.current_tool
        
        stroke_mask = Image.new("L", session["current"].size, 0)
        draw_mask = ImageDraw.Draw(stroke_mask)
        draw_mask.line(self.brush_stroke_points, fill=255, width=size, joint="curve")
        
        stroke_box = stroke_mask.getbbox()
        if not stroke_box:
            return 
            
        stroke_mask_cropped = stroke_mask.crop(stroke_box)
        image_cropped = session["current"].crop(stroke_box)
        
        # We need to get the brush_layer crop, composite, and paste back
        brush_layer_cropped = self.brush_layer.crop(stroke_box)

        if tool == "paint":
            opacity = int(255 * (self.brush_strength_var.get() / 100.0))
            color_rgba = self.paint_color_rgb + (opacity,)
            effect_layer = Image.new("RGBA", image_cropped.size, color_rgba)
            
            # Composite effect layer onto the *existing* brush layer crop
            effect_composite = Image.alpha_composite(brush_layer_cropped, effect_layer)
            # Paste this composite back, masked by the stroke
            self.brush_layer.paste(effect_composite, stroke_box, mask=stroke_mask_cropped)

        elif tool in ["dodge", "burn"]:
            strength = self.brush_strength_var.get() / 100.0
            r, g, b, a = image_cropped.split()
            
            if tool == "burn": # Darken
                factor = 1.0 - strength
                r = r.point(lambda p: int(p * factor))
                g = g.point(lambda p: int(p * factor))
                b = b.point(lambda p: int(p * factor))
            else: # Dodge (Lighten)
                factor = 1.0 + strength
                r = r.point(lambda p: min(255, int(p * factor)))
                g = g.point(lambda p: min(255, int(p * factor)))
                b = b.point(lambda p: min(255, int(p * factor)))

            effect_layer = Image.merge("RGBA", (r, g, b, a))
            # Paste the *effect* layer (from base image) onto the brush layer, masked
            self.brush_layer.paste(effect_layer, stroke_box, mask=stroke_mask_cropped)
        
        elif tool == "soften":
            # --- FIX: Ensure minimum radius > 0 ---
            blur_radius = max(0.1, self.brush_strength_var.get() / 10.0)
            blurred_crop = image_cropped.filter(ImageFilter.GaussianBlur(radius=blur_radius))
            # Paste the *effect* layer (from base image) onto the brush layer, masked
            self.brush_layer.paste(blurred_crop, stroke_box, mask=stroke_mask_cropped)

        # Composite the *entire* updated brush layer onto the base image for preview
        self.brush_preview_image = Image.alpha_composite(session["current"], self.brush_layer)
        self.update_canvas()

    def interpolate_and_stamp(self, x0, y0, x1, y1):
        if not self.current_paste_img_transformed:
            return

        # --- New Spacing Logic ---
        # Use brush size as the "spacing" distance
        spacing = self.brush_size_var.get() / 2.0 
        if spacing < 1:
            spacing = 1

        dx = x1 - x0
        dy = y1 - y0
        distance = math.sqrt(dx**2 + dy**2)
        
        if distance == 0:
            return

        # Calculate number of steps based on spacing
        steps = int(distance / spacing)
        if steps == 0:
            steps = 1
        # --- End New Logic ---

        x_inc = dx / steps
        y_inc = dy / steps

        x, y = float(x0), float(y0)
        
        for _ in range(steps):
            x += x_inc
            y += y_inc
            self.apply_image_stamp(int(x), int(y))


    def apply_image_stamp(self, x, y):
        session = self.get_active_session()
        if not session: return

        if not self.current_paste_img_transformed:
            self.update_paste_transform()
            if not self.current_paste_img_transformed:
                if self.current_tool == "image_brush":
                    self.update_status("Please select a part from a gallery first.")
                return

        img_to_stamp = self.current_paste_img_transformed
        
        # --- New Opacity/Strength Logic ---
        strength = self.brush_strength_var.get() / 100.0
        if strength < 1.0:
            # We need to apply opacity. Easiest way is to create a new image
            # with an alpha mask.
            r, g, b, a = img_to_stamp.split()
            a = a.point(lambda p: int(p * strength))
            img_to_stamp = Image.merge("RGBA", (r, g, b, a))
        # ---
        
        paste_x = x - img_to_stamp.width // 2
        paste_y = y - img_to_stamp.height // 2
        
        try:
            # We must composite, not paste, to respect strength
            temp_img = session["current"].copy()
            temp_img.paste(img_to_stamp, (paste_x, paste_y), mask=img_to_stamp)
            session["current"] = temp_img
            self.image = session["current"]
        except Exception as e:
            print(f"Error stamping image: {e}")

    # --- Color Operations ---
    def pick_color_at(self, img_x, img_y, target):
        session = self.get_active_session()
        if not session: return
        
        self.cancel_brushing()
        self.clear_paste_preview()
        
        r, g, b, a = session["current"].getpixel((img_x, img_y))
        rgb_tuple = (r, g, b)
        hex_color = f"#{r:02x}{g:02x}{b:02x}"
        
        if target == "from":
            self.picked_color_rgb = rgb_tuple
            self.picked_color_preview.config(background=hex_color)
            self.update_status(f"Picked 'From' color: {hex_color}")
        elif target == "to":
            self.replace_color_rgb = rgb_tuple
            self.replace_color_preview.config(background=hex_color)
            self.update_status(f"Picked 'To' color: {hex_color}")
        elif target == "paint":
            self.paint_color_rgb = rgb_tuple
            self.paint_color_preview.config(background=hex_color)
            self.update_status(f"Picked Paint color: {hex_color}")

    def pick_paint_color(self):
        color = colorchooser.askcolor(color=self.paint_color_rgb, title="Choose Paint Color")
        if color and color[0]:
            self.paint_color_rgb = tuple(int(c) for c in color[0])
            self.paint_color_preview.config(background=color[1])
            self.update_status("Paint color set.")

    def pick_replace_color(self):
        color = colorchooser.askcolor(color=self.replace_color_rgb, title="Choose Replacement Color")
        if color and color[0]:
            self.replace_color_rgb = tuple(int(c) for c in color[0])
            self.replace_color_preview.config(background=color[1])
            self.update_status("Replacement color set.")

    def replace_color_advanced(self):
        session = self.get_active_session()
        if not session: return
        
        self.cancel_brushing()
        self.clear_paste_preview()
        
        self.save_state_for_undo()
        self.update_status("Applying color replacement...")
        img_copy = session["current"].copy()
        img_data = img_copy.load()
        
        from_r, from_g, from_b = self.picked_color_rgb
        to_r, to_g, to_b = self.replace_color_rgb
        threshold = self.color_threshold_var.get()
        
        offset_r = to_r - from_r
        offset_g = to_g - from_g
        offset_b = to_b - from_b
        
        clamp = lambda n: max(0, min(255, n)) 
        mask, box = self.create_selection_mask()
        
        if mask and box:
            x_start, y_start, x_end, y_end = map(int, box)
            mask_data = mask.load()
        else:
            x_start, y_start = 0, 0
            x_end, y_end = img_copy.width, img_copy.height
            mask_data = None

        for y in range(y_start, y_end):
            for x in range(x_start, x_end):
                if mask_data and mask_data[x, y] == 0:
                    continue 
                
                r, g, b, a = img_data[x, y]
                diff_r = abs(r - from_r)
                diff_g = abs(g - from_g)
                diff_b = abs(b - from_b)
                avg_dist = (diff_r + diff_g + diff_b) / 3
                
                if avg_dist < threshold:
                    new_r = clamp(r + offset_r)
                    new_g = clamp(g + offset_g)
                    new_b = clamp(b + offset_b)
                    img_data[x, y] = (new_r, new_g, new_b, a)
        
        session["current"] = img_copy
        self.image = img_copy
        self.update_canvas()
        self.update_status("Color replacement applied.")
        
    # --- New Adjustment Panel Functions ---
    def apply_image_adjustments(self):
        session = self.get_active_session()
        if not session: return
            
        self.cancel_brushing()
        self.clear_paste_preview()
            
        self.save_state_for_undo()
        self.update_status("Applying adjustments...")

        b = self.brightness_var.get()
        c = self.contrast_var.get()
        s = self.saturation_var.get()
        v = self.vibrance_var.get()
        r_val = self.red_var.get()
        g_val = self.green_var.get()
        b_val = self.blue_var.get()

        if b == 1.0 and c == 1.0 and s == 1.0 and r_val == 1.0 and g_val == 1.0 and b_val == 1.0 and v == 0.0:
            self.update_status("No adjustments to apply.")
            return

        working_image = session["current"].copy()
        
        # --- Pillow Adjustments ---
        if b != 1.0:
            enhancer = ImageEnhance.Brightness(working_image)
            working_image = enhancer.enhance(b)
        
        if c != 1.0:
            enhancer = ImageEnhance.Contrast(working_image)
            working_image = enhancer.enhance(c)
            
        if s != 1.0:
            enhancer = ImageEnhance.Color(working_image)
            working_image = enhancer.enhance(s)
            
        if r_val != 1.0 or g_val != 1.0 or b_val != 1.0:
            red_band, green_band, blue_band, alpha_band = working_image.split()
            
            if r_val != 1.0:
                red_band = red_band.point(lambda p: min(255, int(p * r_val)))
            if g_val != 1.0:
                green_band = green_band.point(lambda p: min(255, int(p * g_val)))
            if b_val != 1.0:
                blue_band = blue_band.point(lambda p: min(255, int(p * b_val)))
                
            working_image = Image.merge("RGBA", (red_band, green_band, blue_band, alpha_band))
        
        # --- OpenCV Vibrance Adjustment ---
        if v != 0.0:
            cv2_img = self.pil_to_cv2(working_image)
            v_scale = v / 50.0 # Map 0-100 to 0-2.0
            
            # Split BGRA into BGR and Alpha
            bgr = cv2_img[:,:,:3]
            alpha = cv2_img[:,:,3]
            
            # Convert to HSV
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            h, s_channel, v_channel = cv2.split(hsv)
            
            # Calculate vibrance
            s_float = s_channel.astype(np.float32)
            s_new = s_float + (s_float * (1.0 - s_float / 255.0) * v_scale)
            s_new = np.clip(s_new, 0, 255).astype(np.uint8)

            # Merge back
            hsv_new = cv2.merge([h, s_new, v_channel])
            bgr_new = cv2.cvtColor(hsv_new, cv2.COLOR_HSV2BGR)
            
            # Re-add alpha
            bgra_new = cv2.merge([bgr_new, alpha])
            
            working_image = self.cv2_to_pil(bgra_new)
        # --- End OpenCV ---
            
        mask, box = self.create_selection_mask()
        
        if mask:
            session["current"].paste(working_image, (0,0), mask=mask)
        else:
            session["current"] = working_image
            
        self.image = session["current"]
        self.reset_image_adjustments()
        self.update_canvas()
        self.update_status("Adjustments applied.")

    def reset_image_adjustments(self):
        self.brightness_var.set(1.0)
        self.contrast_var.set(1.0)
        self.saturation_var.set(1.0)
        self.vibrance_var.set(0.0)
        self.red_var.set(1.0)
        self.green_var.set(1.0)
        self.blue_var.set(1.0)
        
        self.bright_label.config(text=f"Brightness: {1.0:.2f}")
        self.contrast_label.config(text=f"Contrast: {1.0:.2f}")
        self.sat_label.config(text=f"Saturation: {1.0:.2f}")
        self.vibrance_label.config(text=f"Vibrance: {0.0:.1f}")
        self.red_label.config(text=f"Red: {1.0:.2f}")
        self.green_label.config(text=f"Green: {1.0:.2f}")
        self.blue_label.config(text=f"Blue: {1.0:.2f}")

    # --- New CV2/PIL Converters ---
    def pil_to_cv2(self, pil_image):
        """Converts PIL (RGBA) to OpenCV (BGRA)"""
        # Convert PIL to NumPy array
        rgba = np.array(pil_image)
        # Convert RGBA to BGRA
        bgra = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)
        return bgra

    def cv2_to_pil(self, cv2_image):
        """Converts OpenCV (BGRA) to PIL (RGBA)"""
        # Convert BGRA to RGBA
        rgba = cv2.cvtColor(cv2_image, cv2.COLOR_BGRA2RGBA)
        # Convert NumPy array to PIL Image
        return Image.fromarray(rgba)

    # --- New Magic Wand Functions ---
    def color_distance(self, c1, c2):
        """Calculates Manhattan distance between two RGBA colors."""
        return abs(c1[0]-c2[0]) + abs(c1[1]-c2[1]) + abs(c1[2]-c2[2])

    def perform_flood_fill(self, x, y):
        """Performs a flood fill, returning a mask and bounding box."""
        session = self.get_active_session()
        if not session: return None, None
            
        tolerance = self.color_threshold_var.get()
        target_color = session["current"].getpixel((x, y))
        
        pixels = session["current"].load()
        width, height = session["current"].size
        
        mask = Image.new("1", (width, height), 0)
        draw_mask = ImageDraw.Draw(mask)
        
        queue = collections.deque([(x, y)])
        visited = set([(x, y)])
        
        min_x, max_x, min_y, max_y = x, x, y, y

        while queue:
            px, py = queue.popleft()
            
            if not (0 <= px < width and 0 <= py < height):
                continue
                
            try:
                current_color = pixels[px, py]
            except IndexError:
                continue
                
            if self.color_distance(current_color, target_color) <= tolerance:
                draw_mask.point((px, py), fill=1)
                
                # Update bounds
                min_x = min(min_x, px)
                max_x = max(max_x, px)
                min_y = min(min_y, py)
                max_y = max(max_y, py)
                
                # Add neighbors
                neighbors = [(px+1, py), (px-1, py), (px, py+1), (px, py-1)]
                for neighbor in neighbors:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
                        
        box = (min_x, min_y, max_x, max_y)
        return mask, box
        
    def run_magic_wand(self, x, y):
        self.update_status("Calculating selection...")
        self.canvas.config(cursor="watch")
        self.update() # Force cursor update

        mask, box = self.perform_flood_fill(x, y)
        
        self.canvas.config(cursor="crosshair")
        if not mask:
            self.update_status("Wand selection failed.")
            return

        self.selection_data = {"type": "wand", "mask": mask, "box": box}
        self.draw_wand_visual(mask)
        self.update_status("Magic Wand selection created.")


    # --- Saved Parts & Pasting ---
    def image_to_data_uri(self, img):
        """Converts a PIL Image to a base64 data URI."""
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"

    def data_uri_to_image(self, uri):
        """Converts a base64 data URI to a PIL Image."""
        try:
            b64_str = uri.split(",")[1]
            img_data = base64.b64decode(b64_str)
            return Image.open(io.BytesIO(img_data)).convert("RGBA")
        except Exception as e:
            print(f"Error decoding saved part: {e}")
            return None

    def load_permanent_parts(self):
        try:
            if os.path.exists(self.perm_save_file):
                with open(self.perm_save_file, "r") as f:
                    data_uris = json.load(f)
                
                self.perm_saved_parts = []
                for item in data_uris:
                    # Support old format (list of strings) and new (list of dicts)
                    if isinstance(item, str):
                        img = self.data_uri_to_image(item)
                        name = "Unnamed"
                    else:
                        img = self.data_uri_to_image(item.get("image_uri"))
                        name = item.get("name", "Unnamed")
                        
                    if img:
                        self.perm_saved_parts.append({"name": name, "image": img})
        except Exception as e:
            print(f"Error loading permanent parts: {e}")
            self.perm_saved_parts = []
        
        self.filtered_perm_parts = self.perm_saved_parts.copy() # Init filter list
        self.update_saved_parts_grids()

    def save_permanent_parts(self):
        try:
            data_to_save = []
            for part in self.perm_saved_parts:
                data_to_save.append({
                    "name": part["name"],
                    "image_uri": self.image_to_data_uri(part["image"])
                })
            
            with open(self.perm_save_file, "w") as f:
                json.dump(data_to_save, f, indent=2)
            self.update_status("Permanent part saved.")
        except Exception as e:
            print(f"Error saving permanent parts: {e}")
            self.update_status("Error: Could not save permanent part.")

    def update_saved_parts_grids(self):
        """Updates both temporary and permanent parts grids based on filters."""
        # Force update to get correct width
        self.temp_parts_canvas.update_idletasks()
        self.perm_parts_canvas.update_idletasks()
        
        temp_width = self.temp_parts_canvas.winfo_width()
        perm_width = self.perm_parts_canvas.winfo_width()
        
        self.populate_parts_grid(self.temp_parts_grid_frame, self.temp_saved_parts, "temp", temp_width)
        
        # For perm, use the filtered list
        filter_text = self.perm_parts_filter_var.get().lower()
        if not filter_text:
            self.filtered_perm_parts = self.perm_saved_parts
        else:
            self.filtered_perm_parts = [part for part in self.perm_saved_parts if filter_text in part["name"].lower()]
            
        self.populate_parts_grid(self.perm_parts_grid_frame, self.filtered_perm_parts, "perm", perm_width)
        
        # Update canvas scroll regions
        self.temp_parts_canvas.configure(scrollregion=self.temp_parts_canvas.bbox("all"))
        self.perm_parts_canvas.configure(scrollregion=self.perm_parts_canvas.bbox("all"))


    def populate_parts_grid(self, grid_frame, parts_list, part_type, canvas_width):
        """Helper function to fill a specific grid."""
        for widget in grid_frame.winfo_children():
            widget.destroy()
        
        if part_type == "temp":
            self.temp_tk_images = []
            self.temp_parts_buttons = []
            tk_images_list = self.temp_tk_images
            buttons_list = self.temp_parts_buttons
        else:
            self.perm_tk_images = []
            self.perm_parts_buttons = []
            tk_images_list = self.perm_tk_images
            buttons_list = self.perm_parts_buttons

        # --- NEW: Grid wrapping logic ---
        # Estimate thumb width + padding
        part_item_width = 100 # (80px + 10px padding + 10px margin)
        cols = max(1, int(canvas_width / part_item_width))
        
        row = 0
        col = 0
        # --- End New Logic ---

        for i, part_data in enumerate(parts_list):
            
            if part_type == "temp":
                part_img = part_data
            else:
                part_img = part_data["image"]

            thumb = part_img.copy()
            thumb.thumbnail((80, 80))
            img_tk = ImageTk.PhotoImage(thumb)
            tk_images_list.append(img_tk)
            
            # Frame for each part (image, delete, save)
            part_frame = b.Frame(grid_frame)
            part_frame.grid(row=row, column=col, padx=5, pady=5, sticky="n")

            btn = b.Button(part_frame, image=img_tk, bootstyle="light",
                            command=lambda idx=i, ptype=part_type: self.select_part(idx, ptype))
            btn.pack()
            buttons_list.append(btn)
            
            # --- Add Name Label for Perm parts ---
            if part_type == "perm":
                name_text = part_data["name"]
                if len(name_text) > 12: # Truncate name
                    name_text = name_text[:11] + "..."
                name_label = b.Label(part_frame, text=name_text, wraplength=80, justify=tk.CENTER, bootstyle="inverse-light")
                name_label.pack(fill=tk.X)
            # ---
            
            # --- Button bar ---
            btn_bar = b.Frame(part_frame)
            btn_bar.pack(fill=tk.X, pady=(2,0))
            
            del_btn = b.Button(btn_bar, text="Del", width=3, bootstyle="danger-outline",
                                 command=lambda idx=i, ptype=part_type: self.delete_part(idx, ptype))
            del_btn.pack(side=tk.RIGHT, padx=1)

            if part_type == "temp":
                save_btn = b.Button(btn_bar, text="Save 🔒", width=6, bootstyle="success-outline",
                                      command=lambda idx=i: self.move_part_to_perm(idx))
                save_btn.pack(side=tk.LEFT, padx=1)
            
            # --- *** NEW: Add Rename button for perm parts *** ---
            elif part_type == "perm":
                ren_btn = b.Button(btn_bar, text="Edit", width=4, bootstyle="info-outline",
                                     command=lambda idx=i: self.rename_part(idx))
                ren_btn.pack(side=tk.LEFT, padx=1)
            # --- *** END NEW *** ---

            # --- NEW: Increment col/row ---
            col += 1
            if col >= cols:
                col = 0
                row += 1
            # ---


    def move_part_to_perm(self, index):
        if 0 <= index < len(self.temp_saved_parts):
            part = self.temp_saved_parts.pop(index)
            
            name = Querybox.get_string("Enter a name for this part:", title="Save Part")
            if not name:
                self.temp_saved_parts.insert(index, part) # Add it back
                self.update_status("Move cancelled.")
                return

            self.perm_saved_parts.append({"name": name, "image": part})
            self.save_permanent_parts()
            
            self.update_saved_parts_grids() # This will refresh temp
            self.on_perm_parts_filter_change() # This will refresh perm
            
            self.update_status("Part moved to Permanent.")

    def delete_part(self, index, part_type):
        if part_type == "temp":
            if 0 <= index < len(self.temp_saved_parts):
                self.temp_saved_parts.pop(index)
                if self.selected_part_type == "temp" and self.selected_part_index == index:
                    self.select_part(None, None) # Deselect
                self.update_saved_parts_grids()
                self.update_status("Temporary part deleted.")
        
        elif part_type == "perm":
            if 0 <= index < len(self.filtered_perm_parts):
                part_to_delete = self.filtered_perm_parts[index]
                
                if self.selected_part_type == "perm" and self.selected_part_index == index:
                    self.select_part(None, None) # Deselect
                
                self.perm_saved_parts.remove(part_to_delete) # Remove from master list
                self.save_permanent_parts() # Save changes
                
                # Refresh the filtered view
                self.on_perm_parts_filter_change() 
                
                self.update_status("Permanent part deleted.")

    def rename_part(self, index):
        """Renames a permanent part."""
        if not (0 <= index < len(self.filtered_perm_parts)):
            return # Index out of bounds

        part_to_rename = self.filtered_perm_parts[index]
        old_name = part_to_rename["name"]

        new_name = Querybox.get_string("Enter new name:", title="Rename Part", initialvalue=old_name)

        if new_name and new_name != old_name:
            # Find the part in the master list and update it
            for part in self.perm_saved_parts:
                if part is part_to_rename:
                    part["name"] = new_name
                    break
            
            self.save_permanent_parts() # Save the change
            self.on_perm_parts_filter_change() # Refresh the filtered view
            self.update_status(f"Part renamed to '{new_name}'.")
        else:
            self.update_status("Rename cancelled.")


    def select_part(self, index, part_type):
        self.clear_paste_preview()
        
        self.selected_part_index = index
        self.selected_part_type = part_type
        
        # Update button appearance for *both* grids
        for i, btn in enumerate(self.temp_parts_buttons):
            if part_type == "temp" and i == index:
                btn.config(bootstyle="primary") # Selected style
            else:
                btn.config(bootstyle="light") # Default style
        
        for i, btn in enumerate(self.perm_parts_buttons):
            if part_type == "perm" and i == index:
                btn.config(bootstyle="primary") # Selected style
            else:
                btn.config(bootstyle="light") # Default style
        
        if index is not None and part_type is not None:
            if part_type == "temp":
                self.current_paste_img_original = self.temp_saved_parts[index]
            else:
                # Use the filtered list to get the correct part
                self.current_paste_img_original = self.filtered_perm_parts[index]["image"] 

            self.tool_var.set("paste")
            self.set_tool() 
            
            self.paste_scale_var.set(1.0)
            self.paste_rotation_var.set(0)
            
            self.update_paste_transform() 
            self.update_status(f"Part selected. Use sliders to adjust. Click/drag on image.")
            self.canvas.focus_set() # <--- PASTE/ENTER FIX
        else:
            # --- FIX: Removed the tool-setting logic to prevent recursion ---
            self.current_paste_img_original = None
            self.current_paste_img_transformed = None


    def clear_paste_preview(self):
        """Cancels the current paste operation."""
        if self.paste_preview_id:
            for item_id in self.paste_preview_id:
                self.canvas.delete(item_id)
        self.paste_preview_id = None
        self.current_paste_img_tk = None
        self.done_pasting_button.config(state=tk.DISABLED)
        self.done_pasting_button.pack_forget() # Hide button
        
        if self.current_tool == "paste":
            self.update_status("Paste cancelled. Part is still selected.")

    def update_paste_transform(self):
        if self.current_paste_img_original is None:
            # Check if a part is selected, if so, set it
            if self.selected_part_index is not None and self.selected_part_type is not None:
                if self.selected_part_type == "temp":
                    self.current_paste_img_original = self.temp_saved_parts[self.selected_part_index]
                else:
                    try:
                        self.current_paste_img_original = self.filtered_perm_parts[self.selected_part_index]["image"]
                    except IndexError:
                        # This can happen if filter changes while a part is selected
                        self.select_part(None, None) # Deselect
                        self.current_paste_img_transformed = None
                        return
            else:
                self.current_paste_img_transformed = None
                return
            
        try:
            scale = self.paste_scale_var.get()
            rotation = int(self.paste_rotation_var.get())
            
            new_width = int(self.current_paste_img_original.width * scale)
            new_height = int(self.current_paste_img_original.height * scale)
            
            if new_width < 1 or new_height < 1:
                scaled_part = self.current_paste_img_original.resize((1, 1), Image.LANCZOS)
            else:
                scaled_part = self.current_paste_img_original.resize((new_width, new_height), Image.LANCZOS)
            
            self.current_paste_img_transformed = scaled_part.rotate(rotation, expand=True, resample=Image.BICUBIC)
            
        except Exception as e:
            print(f"Error in paste transform: {e}")
            self.current_paste_img_transformed = None

    def draw_paste_preview(self):
        if self.paste_preview_id:
            for item_id in self.paste_preview_id:
                self.canvas.delete(item_id)
            
        if not self.current_paste_img_transformed or not self.display_image:
            return

        img_x_topleft, img_y_topleft = self.current_paste_pos
        canvas_x_topleft, canvas_y_topleft = self.image_to_canvas_coords(img_x_topleft, img_y_topleft)
        
        if canvas_x_topleft is None:
            return

        try:
            preview_w = int(self.current_paste_img_transformed.width * self.zoom_level)
            preview_h = int(self.current_paste_img_transformed.height * self.zoom_level)

            if preview_w < 1 or preview_h < 1:
                self.clear_paste_preview()
                return

            scaled_paste_img = self.current_paste_img_transformed.resize((preview_w, preview_h), Image.LANCZOS)
            self.current_paste_img_tk = ImageTk.PhotoImage(scaled_paste_img)
        except Exception as e:
            print(f"Error creating paste preview: {e}")
            return
            
        ACCENT_COLOR = self.style.colors.primary
        preview_group = []
        
        img_id = self.canvas.create_image(
            canvas_x_topleft, canvas_y_topleft, 
            anchor=tk.NW, 
            image=self.current_paste_img_tk
        )
        preview_group.append(img_id)

        rect_id = self.canvas.create_rectangle(
            canvas_x_topleft, canvas_y_topleft,
            canvas_x_topleft + preview_w, canvas_y_topleft + preview_h,
            outline=ACCENT_COLOR, dash=(5,5)
        )
        preview_group.append(rect_id)
        
        self.paste_preview_id = preview_group # Store all IDs
        # Only show "Done" button if we are in the actual Paste tool
        if self.current_tool == "paste":
            self.done_pasting_button.config(state=tk.NORMAL) # Show button
            self.done_pasting_button.pack(fill=tk.X, pady=5, side=tk.BOTTOM)

    def finalize_paste(self, show_update=True):
        session = self.get_active_session()
        if not session or not self.current_paste_img_transformed or not self.paste_preview_id:
            self.clear_paste_preview()
            return
            
        self.save_state_for_undo() # Save state before applying
        paste_x, paste_y = self.current_paste_pos
        
        temp_img = session["current"].copy()
        temp_img.paste(self.current_paste_img_transformed, (paste_x, paste_y), mask=self.current_paste_img_transformed)
        session["current"] = temp_img
        self.image = temp_img
        
        self.update_canvas() 
        if show_update:
            self.update_status("Part pasted.")
        
        # Deselect part
        self.select_part(None, None)
        self.tool_var.set("None")
        self.set_tool()

    # --- NEW: Resize Dialog and Function ---
    def open_resize_dialog(self, event=None):
        session = self.get_active_session()
        if not session:
            self.update_status("No image is open to resize.")
            return

        original_width, original_height = session["current"].size

        dialog = b.Toplevel(self, title="Resize Image")
        dialog.transient(self)
        dialog.grab_set()
        
        main_frame = b.Frame(dialog, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        width_var = tk.IntVar(value=original_width)
        height_var = tk.IntVar(value=original_height)
        aspect_ratio = original_width / original_height
        keep_aspect_var = tk.BooleanVar(value=True)

        # Use trace_id lists to prevent recursion
        width_trace_id = [None]
        height_trace_id = [None]

        def on_width_change(*args):
            if keep_aspect_var.get():
                # Temporarily remove height trace
                if height_trace_id[0]:
                    height_var.trace_vdelete("w", height_trace_id[0])
                try:
                    new_width = width_var.get()
                    new_height = int(new_width / aspect_ratio)
                    height_var.set(new_height)
                except:
                    pass # Ignore errors from empty box
                # Add height trace back
                height_trace_id[0] = height_var.trace_add("write", on_height_change)


        def on_height_change(*args):
            if keep_aspect_var.get():
                # Temporarily remove width trace
                if width_trace_id[0]:
                    width_var.trace_vdelete("w", width_trace_id[0])
                try:
                    new_height = height_var.get()
                    new_width = int(new_height * aspect_ratio)
                    width_var.set(new_width)
                except:
                    pass # Ignore errors from empty box
                # Add width trace back
                width_trace_id[0] = width_var.trace_add("write", on_width_change)

        width_trace_id[0] = width_var.trace_add("write", on_width_change)
        height_trace_id[0] = height_var.trace_add("write", on_height_change)

        # Width
        w_frame = b.Frame(main_frame)
        b.Label(w_frame, text="Width:", width=10).pack(side=tk.LEFT)
        b.Spinbox(w_frame, from_=1, to=99999, textvariable=width_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        w_frame.pack(fill=tk.X, pady=5)
        
        # Height
        h_frame = b.Frame(main_frame)
        b.Label(h_frame, text="Height:", width=10).pack(side=tk.LEFT)
        b.Spinbox(h_frame, from_=1, to=99999, textvariable=height_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        h_frame.pack(fill=tk.X, pady=5)

        # Keep Aspect Ratio
        b.Checkbutton(main_frame, text="Maintain aspect ratio", variable=keep_aspect_var, bootstyle="primary").pack(pady=10)

        def on_ok():
            try:
                w = width_var.get()
                h = height_var.get()
                if w < 1 or h < 1:
                    raise ValueError("Dimensions must be > 0")
                
                self.apply_resize(w, h)
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Invalid Input", f"Please enter valid numbers for width and height.\n{e}", parent=dialog)

        # Buttons
        btn_frame = b.Frame(main_frame)
        b.Button(btn_frame, text="OK", command=on_ok, bootstyle="primary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=5)
        b.Button(btn_frame, text="Cancel", command=dialog.destroy, bootstyle="secondary").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=5)
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        dialog.update_idletasks()
        dialog_width = dialog.winfo_width()
        dialog_height = dialog.winfo_height()
        main_x, main_y, main_w, main_h = self.winfo_x(), self.winfo_y(), self.winfo_width(), self.winfo_height()
        center_x = main_x + (main_w // 2) - (dialog_width // 2)
        center_y = main_y + (main_h // 2) - (dialog_height // 2)
        dialog.geometry(f"+{center_x}+{center_y}")

    def apply_resize(self, new_width, new_height):
        session = self.get_active_session()
        if not session: return
        
        self.save_state_for_undo()
        
        session["current"] = session["current"].resize((new_width, new_height), Image.LANCZOS)
        self.image = session["current"]
        self.zoom_fit_screen()
        self.update_status(f"Image resized to {new_width}x{new_height}")

    # --- Automation Functions ---
    def load_automations(self):
        try:
            if os.path.exists(self.automation_save_file):
                with open(self.automation_save_file, "r") as f:
                    self.automations = json.load(f)
            else:
                self.automations = {}
        except Exception as e:
            print(f"Error loading automations: {e}")
            self.automations = {}
        self.update_automation_selector_ui()
        self.update_automation_checklist_ui()

    def save_automations(self):
        try:
            with open(self.automation_save_file, "w") as f:
                json.dump(self.automations, f, indent=2)
            self.update_status("Automation sequence saved.")
        except Exception as e:
            print(f"Error saving automations: {e}")
            self.update_status("Error: Could not save automations.")

    def new_automation_sequence(self):
        if len(self.automations) >= MAX_AUTOMATIONS:
            Messagebox.show_warning(f"Maximum of {MAX_AUTOMATIONS} sequences reached.", title="Limit Reached")
            return
            
        name = Querybox.get_string("Enter a name for the new sequence:", title="New Automation Sequence")
        if name and name not in self.automations:
            self.automations[name] = [] # Add empty list of steps
            self.update_automation_selector_ui()
            self.automation_selector_var.set(name)
            self.on_automation_select(None)
            self.update_automation_checklist_ui()
            self.save_automations()
        elif name in self.automations:
            Messagebox.show_error("Name already exists.", title="Error")

    def rename_automation_sequence(self):
        old_name = self.automation_selector_var.get()
        if not old_name:
            Messagebox.show_warning("Please select a sequence to rename.", title="No Sequence")
            return
            
        new_name = Querybox.get_string("Enter new name:", title="Rename Sequence", initialvalue=old_name)
        
        if new_name and new_name != old_name and new_name not in self.automations:
            self.automations[new_name] = self.automations.pop(old_name)
            self.update_automation_selector_ui()
            self.automation_selector_var.set(new_name)
            self.update_automation_checklist_ui()
            self.save_automations()
        elif new_name in self.automations:
            Messagebox.show_error("Name already exists.", title="Error")

    def delete_automation_sequence(self):
        name = self.automation_selector_var.get()
        if not name:
            Messagebox.show_warning("Please select a sequence to delete.", title="No Sequence")
            return
        
        result = Messagebox.yesno(f"Are you sure you want to permanently delete '{name}'?", title="Confirm Delete")
        
        if result == "Yes":  # Check if user clicked Yes
            if name in self.automations:
                del self.automations[name]
                self.automation_selector_var.set("")
                self.update_automation_selector_ui()
                self.on_automation_select(None)
                self.update_automation_checklist_ui()
                self.save_automations()

    def update_automation_selector_ui(self):
        names = list(self.automations.keys())
        if names:
            self.automation_selector.config(values=names)
            if not self.automation_selector_var.get() in names:
                self.automation_selector_var.set(names[0])
                self.on_automation_select(None)
        else:
            self.automation_selector.config(values=[])
            self.automation_selector_var.set("")
            self.on_automation_select(None)

    def on_automation_select(self, event):
        self.update_automation_list_ui()

    def choose_automation_location(self):
        directory = filedialog.askdirectory(title="Select Output Folder")
        if directory:
            self.automation_output_dir = directory
            self.automation_loc_label.config(text=os.path.basename(directory))
            self.automation_run_button.config(state=tk.NORMAL)
        
    def update_automation_list_ui(self):
        for widget in self.automation_list_frame.winfo_children():
            widget.destroy()
            
        current_sequence_name = self.automation_selector_var.get()
        steps = self.automations.get(current_sequence_name)
            
        if not steps:
            b.Label(self.automation_list_frame, text="No steps added.", bootstyle="inverse-light").pack(pady=10)
            return
            
        for i, step in enumerate(steps):
            step_frame = b.Frame(self.automation_list_frame)
            step_text = f"{i+1}. {step['name']}"
            b.Label(step_frame, text=step_text, anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
            
            # --- New: Add delete button for individual step ---
            del_btn = b.Button(step_frame, text="X", width=2, bootstyle="danger-outline",
                               command=lambda idx=i: self.delete_automation_step(idx))
            del_btn.pack(side=tk.RIGHT)
            
            step_frame.pack(fill=tk.X)
            
    def update_automation_checklist_ui(self):
        for widget in self.automation_checklist_frame.winfo_children():
            widget.destroy()
        
        self.automation_check_vars = {}
        if not self.automations:
            b.Label(self.automation_checklist_frame, text="No sequences created.", bootstyle="inverse-light").pack()
            return
            
        for name in self.automations.keys():
            var = tk.BooleanVar(value=True)
            self.automation_check_vars[name] = var
            b.Checkbutton(self.automation_checklist_frame, text=name, variable=var).pack(anchor="w")

    def delete_automation_step(self, index):
        current_sequence_name = self.automation_selector_var.get()
        if current_sequence_name and 0 <= index < len(self.automations[current_sequence_name]):
            step_name = self.automations[current_sequence_name][index]['name']
            
            # --- FIX: Check for string "Yes" ---
            result = Messagebox.yesno(f"Are you sure you want to delete step:\n{step_name}?", title="Delete Step?", parent=self)
            if result == "Yes": # This is the fix
                self.automations[current_sequence_name].pop(index)
                self.update_automation_list_ui()
                self.save_automations()

    def clear_automation_steps(self):
        current_sequence_name = self.automation_selector_var.get()
        if current_sequence_name and self.automations.get(current_sequence_name):
            if Messagebox.yesno(f"Clear all steps for '{current_sequence_name}'?", title="Confirm Clear"):
                self.automations[current_sequence_name] = []
                self.update_automation_list_ui()
                self.save_automations()

    def show_add_step_dialog(self):
        current_sequence_name = self.automation_selector_var.get()
        if not current_sequence_name:
            Messagebox.show_warning("Please select or create an automation sequence first.", title="No Sequence")
            return
            
        if len(self.automations[current_sequence_name]) >= MAX_AUTOMATION_STEPS:
            messagebox.showwarning("Limit Reached", f"You can add a maximum of {MAX_AUTOMATION_STEPS} steps.")
            return

        dialog = b.Toplevel(self)
        dialog.transient(self)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()  # Ensure geometry is calculated
        window_width = 450  # Set desired width
        window_height = 300  # Set desired height
        screen_width = dialog.winfo_screenwidth()
        screen_height = dialog.winfo_screenheight()
        x = (screen_width - window_width) // 2
        y = (screen_height - window_height) // 2
        dialog.geometry(f"{window_width}x{window_height}+{x}+{y}")
        
        dialog_frame = b.Frame(dialog, padding=15)
        dialog_frame.pack(fill=tk.BOTH, expand=True)

        b.Label(dialog_frame, text="Select Action:").pack(pady=(0,5))
        
        action_var = tk.StringVar()
        action_menu = b.Combobox(dialog_frame, textvariable=action_var, state="readonly",
                                 values=["Rotate", "Grayscale", "Brightness", "Contrast", 
                                         "Saturation", "Vibrance", "Red", "Green", "Blue",
                                         "Color Replace", "Resize"])
        action_menu.pack(fill=tk.X, pady=5)
        
        options_frame = b.Frame(dialog_frame)
        options_frame.pack(fill=tk.X, pady=10)

        def on_action_select(event):
            for widget in options_frame.winfo_children():
                widget.destroy()
            
            action = action_var.get()
            
            if action == "Rotate":
                b.Label(options_frame, text="Value:").pack(side=tk.LEFT, padx=5)
                val = b.Combobox(options_frame, values=["90", "180", "270"], state="readonly")
                val.current(0)
                val.pack(side=tk.LEFT, fill=tk.X, expand=True)
                dialog.add_step_data = lambda: ({"action": "rotate", "value": int(val.get())}, f"Rotate: {val.get()}°")

            elif action == "Grayscale":
                b.Label(options_frame, text="No options needed.").pack()
                dialog.add_step_data = lambda: ({"action": "grayscale"}, "Grayscale")
            
            elif action in ["Brightness", "Contrast", "Saturation", "Red", "Green", "Blue"]:
                b.Label(options_frame, text="Value (0.0 - 2.0):").pack(side=tk.LEFT, padx=5)
                val = b.Spinbox(options_frame, from_=0.0, to=2.0, increment=0.1, format="%.2f")
                val.set(1.0)
                val.pack(side=tk.LEFT, fill=tk.X, expand=True)
                action_key = action.lower()
                dialog.add_step_data = lambda: ({"action": action_key, "value": float(val.get())}, f"{action}: {val.get()}")
                
            elif action == "Vibrance":
                b.Label(options_frame, text="Value (0 - 100):").pack(side=tk.LEFT, padx=5)
                val = b.Spinbox(options_frame, from_=0.0, to=100.0, increment=1.0, format="%.1f")
                val.set(20.0)
                val.pack(side=tk.LEFT, fill=tk.X, expand=True)
                dialog.add_step_data = lambda: ({"action": "vibrance", "value": float(val.get())}, f"Vibrance: {val.get()}")
                
            elif action == "Color Replace":
                # This is complex. We'll use the *currently selected* colors.
                from_hex = f"#{self.picked_color_rgb[0]:02x}{self.picked_color_rgb[1]:02x}{self.picked_color_rgb[2]:02x}"
                to_hex = f"#{self.replace_color_rgb[0]:02x}{self.replace_color_rgb[1]:02x}{self.replace_color_rgb[2]:02x}"
                thresh = self.color_threshold_var.get()
                
                b.Label(options_frame, text=f"From: {from_hex} (current)").pack(anchor="w")
                b.Label(options_frame, text=f"To: {to_hex} (current)").pack(anchor="w")
                b.Label(options_frame, text=f"Threshold: {thresh} (current)").pack(anchor="w")
                
                data = {"action": "color_replace", 
                        "from": self.picked_color_rgb, 
                        "to": self.replace_color_rgb, 
                        "threshold": thresh}
                dialog.add_step_data = lambda: (data, f"Color Replace: {from_hex} -> {to_hex}")

            elif action == "Resize":
                session = self.get_active_session()
                if session:
                    w, h = session["original"].size
                else:
                    w, h = 800, 600

                w_frame = b.Frame(options_frame)
                b.Label(w_frame, text="Width:").pack(side=tk.LEFT, padx=5,  width=10)
                width_var = tk.IntVar(value=w)
                b.Spinbox(w_frame, from_=1, to=99999, textvariable=width_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
                w_frame.pack(fill=tk.X, pady=2)
                
                h_frame = b.Frame(options_frame)
                b.Label(h_frame, text="Height:").pack(side=tk.LEFT, padx=5, width=10)
                height_var = tk.IntVar(value=h)
                b.Spinbox(h_frame, from_=1, to=99999, textvariable=height_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
                h_frame.pack(fill=tk.X, pady=2)
                
                aspect_var = tk.BooleanVar(value=True)
                b.Checkbutton(options_frame, text="Maintain aspect ratio", variable=aspect_var, bootstyle="primary").pack(pady=5)

                dialog.add_step_data = lambda: ({"action": "resize", "width": width_var.get(), "height": height_var.get(), "keep_aspect": aspect_var.get()}, 
                                                f"Resize: {width_var.get()}x{height_var.get()}")

        action_menu.bind("<<ComboboxSelected>>", on_action_select)
        
        def add_and_close():
            try:
                step_data, step_name = dialog.add_step_data()
                step_data["name"] = step_name # Add the name for the UI
                self.automations[current_sequence_name].append(step_data)
                self.update_automation_list_ui()
                self.save_automations()
                dialog.destroy()
            except AttributeError:
                messagebox.showerror("Error", "Please select an action first.", parent=dialog)
            except Exception as e:
                messagebox.showerror("Error", f"Could not add step: {e}", parent=dialog)

        b.Button(dialog_frame, text="Add Step", command=add_and_close, bootstyle="primary").pack(fill=tk.X, pady=(15,0))
        action_menu.current(0)
        on_action_select(None)


    def run_automation(self):
        if not self.automation_output_dir:
            messagebox.showwarning("No Location", "Please choose an output location first.")
            return
            
        if not self.image_sessions:
            messagebox.showwarning("No Images", "Please open images to automate first.")
            return

        selected_sequences = [name for name, var in self.automation_check_vars.items() if var.get()]
        if not selected_sequences:
            messagebox.showwarning("No Sequences", "Please check at least one automation sequence to run.")
            return

        self.automation_progress.pack(fill=tk.X, pady=5)
        self.automation_progress.config(value=0)
        self.automation_run_button.config(state=tk.DISABLED)
        self.update()
        
        total_images = len(self.image_sessions)
        total_steps = total_images * len(selected_sequences)
        current_step = 0
        
        try:
            for session in self.image_sessions.values():
                for sequence_name in selected_sequences:
                    current_step += 1
                    self.update_status(f"Processing {current_step}/{total_steps}: {session['filename']} ({sequence_name})...")
                    
                    # Always start from the original image
                    current_image = session["original"].copy()
                    steps = self.automations.get(sequence_name, [])
                    
                    # Apply each step
                    for step in steps:
                        current_image = self.run_automation_step(current_image, step)
                    
                    # Save the final image
                    base, ext = os.path.splitext(session["filename"])
                    new_filename = f"{base}_{sequence_name}{ext}"
                    save_path = os.path.join(self.automation_output_dir, new_filename)

                    if ext.lower() not in [".jpg", ".jpeg"]:
                        save_path = os.path.join(self.automation_output_dir, f"{base}_{sequence_name}.png")
                    
                    save_img = current_image
                    if save_path.lower().endswith(".jpg") or save_path.lower().endswith(".jpeg"):
                        if save_img.mode == 'RGBA':
                            save_img = save_img.convert('RGB')
                    
                    save_img.save(save_path)
                    
                    # Update progress bar
                    self.automation_progress.config(value=(current_step / total_steps) * 100)
                    self.update_idletasks() # Force UI refresh
            
            messagebox.showinfo("Automation Complete", f"Successfully processed {total_images} images with {len(selected_sequences)} sequences.")

        except Exception as e:
            messagebox.showerror("Automation Error", f"An error occurred: {e}")
        
        finally:
            self.automation_progress.pack_forget()
            self.automation_run_button.config(state=tk.NORMAL)
            self.update_status("Automation finished.")
            
    def run_automation_step(self, image, step):
        """Applies a single automation step to a PIL image and returns it."""
        action = step["action"]
        
        if action == "rotate":
            image = image.rotate(step["value"], expand=True)
        elif action == "grayscale":
            image = ImageOps.grayscale(image).convert("RGBA")
        elif action == "brightness":
            enhancer = ImageEnhance.Brightness(image)
            image = enhancer.enhance(step["value"])
        elif action == "contrast":
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(step["value"])
        elif action == "saturation":
            enhancer = ImageEnhance.Color(image)
            image = enhancer.enhance(step["value"])
        elif action in ["red", "green", "blue"]:
            r, g, b, a = image.split()
            if action == "red":
                r = r.point(lambda p: min(255, int(p * step["value"])))
            elif action == "green":
                g = g.point(lambda p: min(255, int(p * step["value"])))
            elif action == "blue":
                b = b.point(lambda p: min(255, int(p * step["value"])))
            image = Image.merge("RGBA", (r, g, b, a))
        elif action == "vibrance":
            cv2_img = self.pil_to_cv2(image)
            v_scale = step["value"] / 50.0
            bgr, alpha = cv2_img[:,:,:3], cv2_img[:,:,3]
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            h, s, v = cv2.split(hsv)
            s_float = s.astype(np.float32)
            s_new = np.clip(s_float + (s_float * (1.0 - s_float / 255.0) * v_scale), 0, 255).astype(np.uint8)
            bgr_new = cv2.cvtColor(cv2.merge([h, s_new, v]), cv2.COLOR_HSV2BGR)
            image = self.cv2_to_pil(cv2.merge([bgr_new, alpha]))
        elif action == "color_replace":
            img_data = image.load()
            from_r, from_g, from_b = step["from"]
            to_r, to_g, to_b = step["to"]
            threshold = step["threshold"]
            offset_r, offset_g, offset_b = to_r - from_r, to_g - from_g, to_b - from_b
            clamp = lambda n: max(0, min(255, n)) 
            
            for y in range(image.height):
                for x in range(image.width):
                    r, g, b, a = img_data[x, y]
                    avg_dist = (abs(r - from_r) + abs(g - from_g) + abs(b - from_b)) / 3
                    if avg_dist < threshold:
                        new_r = clamp(r + offset_r)
                        new_g = clamp(g + offset_g)
                        new_b = clamp(b + offset_b)
                        img_data[x, y] = (new_r, new_g, new_b, a)
        elif action == "resize":
            w, h = image.size
            new_w, new_h = step["width"], step["height"]
            
            if step["keep_aspect"]:
                aspect = w / h
                # Calculate new dimensions based on aspect ratio
                # This logic ensures the new image fits *within* the specified w/h
                if new_w / new_h > aspect:
                    # New box is wider than old image, so height is the constraint
                    new_w = int(new_h * aspect)
                else:
                    # New box is taller than old image, so width is the constraint
                    new_h = int(new_w / aspect)
            
            image = image.resize((new_w, new_h), Image.LANCZOS)

        return image

    # --- Utility ---
    def update_status(self, msg):
        self.status_bar.config(text=msg)

if __name__ == "__main__":
    app = ImageEditor()
    app.mainloop()