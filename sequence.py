#!/usr/bin/env python3
"""
UML Sequence Diagram Editor
A GUI application for creating sequence diagrams with lifelines, messages, and activations.
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog, colorchooser
import json
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Tuple
from enum import Enum
import math


class MessageType(Enum):
    SYNC = "sync"           # Solid line, filled arrow
    ASYNC = "async"         # Solid line, open arrow
    RETURN = "return"       # Dashed line, open arrow
    SELF = "self"           # Self-referencing message


@dataclass
class Lifeline:
    id: str
    name: str
    x: int
    y: int = 50
    width: int = 100
    height: int = 40
    color: str = "#E3F2FD"
    border_color: str = "#1976D2"
    
    def get_center_x(self) -> int:
        return self.x + self.width // 2
    
    def get_line_start_y(self) -> int:
        return self.y + self.height


@dataclass
class Activation:
    id: str
    lifeline_id: str
    start_y: int
    end_y: int
    width: int = 16
    color: str = "#BBDEFB"
    border_color: str = "#1976D2"


@dataclass 
class Message:
    id: str
    source_lifeline_id: str
    target_lifeline_id: str
    y: int
    text: str = ""
    message_type: str = "sync"
    source_activation_id: Optional[str] = None
    target_activation_id: Optional[str] = None


class SequenceDiagramEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("UML Sequence Diagram Editor")
        self.root.geometry("1200x800")
        
        # Data storage
        self.lifelines: dict[str, Lifeline] = {}
        self.activations: dict[str, Activation] = {}
        self.messages: dict[str, Message] = {}
        self.id_counter = 0
        
        # Selection and interaction state
        self.selected_item = None
        self.selected_type = None
        self.drag_data = {"x": 0, "y": 0, "item": None}
        self.current_tool = "select"
        
        # For interaction creation (message + activation)
        self.interaction_state = None
        
        # Track current Y position for new interactions
        self.next_interaction_y = 120
        
        # Track if we're in the middle of a drag operation
        self.drag_started = False
        
        # Canvas item to data mapping
        self.canvas_to_data = {}
        
        # Undo/Redo stacks
        self.undo_stack = []
        self.redo_stack = []
        self.max_undo_levels = 50
        
        self.setup_ui()
        self.bind_events()
        
    def save_state(self):
        """Save current state to undo stack."""
        state = {
            "lifelines": {k: asdict(v) for k, v in self.lifelines.items()},
            "activations": {k: asdict(v) for k, v in self.activations.items()},
            "messages": {k: asdict(v) for k, v in self.messages.items()},
            "id_counter": self.id_counter,
            "next_interaction_y": self.next_interaction_y
        }
        self.undo_stack.append(json.dumps(state))
        # Limit undo stack size
        if len(self.undo_stack) > self.max_undo_levels:
            self.undo_stack.pop(0)
        # Clear redo stack when new action is performed
        self.redo_stack.clear()
        
    def undo(self):
        """Undo the last action."""
        if not self.undo_stack:
            self.status_var.set("Nothing to undo")
            return
            
        # Save current state to redo stack
        current_state = {
            "lifelines": {k: asdict(v) for k, v in self.lifelines.items()},
            "activations": {k: asdict(v) for k, v in self.activations.items()},
            "messages": {k: asdict(v) for k, v in self.messages.items()},
            "id_counter": self.id_counter,
            "next_interaction_y": self.next_interaction_y
        }
        self.redo_stack.append(json.dumps(current_state))
        
        # Restore previous state
        state_json = self.undo_stack.pop()
        self._restore_state(state_json)
        self.status_var.set("Undo")
        
    def redo(self):
        """Redo the last undone action."""
        if not self.redo_stack:
            self.status_var.set("Nothing to redo")
            return
            
        # Save current state to undo stack
        current_state = {
            "lifelines": {k: asdict(v) for k, v in self.lifelines.items()},
            "activations": {k: asdict(v) for k, v in self.activations.items()},
            "messages": {k: asdict(v) for k, v in self.messages.items()},
            "id_counter": self.id_counter,
            "next_interaction_y": self.next_interaction_y
        }
        self.undo_stack.append(json.dumps(current_state))
        
        # Restore redo state
        state_json = self.redo_stack.pop()
        self._restore_state(state_json)
        self.status_var.set("Redo")
        
    def _restore_state(self, state_json: str):
        """Restore state from JSON string."""
        data = json.loads(state_json)
        self.lifelines = {k: Lifeline(**v) for k, v in data.get("lifelines", {}).items()}
        self.activations = {k: Activation(**v) for k, v in data.get("activations", {}).items()}
        self.messages = {k: Message(**v) for k, v in data.get("messages", {}).items()}
        self.id_counter = data.get("id_counter", 0)
        self.next_interaction_y = data.get("next_interaction_y", 120)
        
        self.selected_item = None
        self.selected_type = None
        self.redraw()
        self.update_elements_list()
        self.clear_properties_panel()
        
    def setup_ui(self):
        # Main container
        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Toolbar
        self.create_toolbar()
        
        # Left panel for properties
        self.create_left_panel()
        
        # Canvas area with scrollbars
        self.create_canvas()
        
        # Status bar
        self.create_status_bar()
        
    def create_toolbar(self):
        toolbar = ttk.Frame(self.main_frame)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)
        
        # Tool buttons
        ttk.Label(toolbar, text="Tools:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.tool_var = tk.StringVar(value="select")
        
        tools = [
            ("Select", "select", "Select and move elements"),
            ("Lifeline", "lifeline", "Add a new lifeline"),
            ("Interaction", "interaction", "Click source → target lifeline to add message + activation"),
            ("Self Call", "self_call", "Add a self-referencing call with activation"),
        ]
        
        for text, value, tooltip in tools:
            btn = ttk.Radiobutton(toolbar, text=text, variable=self.tool_var, 
                                  value=value, command=self.on_tool_change)
            btn.pack(side=tk.LEFT, padx=2)
            self.create_tooltip(btn, tooltip)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        # Undo/Redo buttons
        ttk.Label(toolbar, text="Edit:").pack(side=tk.LEFT, padx=(0, 5))
        
        undo_btn = ttk.Button(toolbar, text="Undo", command=self.undo)
        undo_btn.pack(side=tk.LEFT, padx=2)
        self.create_tooltip(undo_btn, "Undo last action (Ctrl+Z)")
        
        redo_btn = ttk.Button(toolbar, text="Redo", command=self.redo)
        redo_btn.pack(side=tk.LEFT, padx=2)
        self.create_tooltip(redo_btn, "Redo last action (Ctrl+Y)")
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        # Action buttons
        ttk.Label(toolbar, text="Actions:").pack(side=tk.LEFT, padx=(0, 5))
        
        delete_btn = ttk.Button(toolbar, text="Delete", command=self.delete_selected)
        delete_btn.pack(side=tk.LEFT, padx=2)
        self.create_tooltip(delete_btn, "Delete selected element (Del)")
        
        clear_btn = ttk.Button(toolbar, text="Clear All", command=self.clear_all)
        clear_btn.pack(side=tk.LEFT, padx=2)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        # File operations
        ttk.Label(toolbar, text="File:").pack(side=tk.LEFT, padx=(0, 5))
        
        save_btn = ttk.Button(toolbar, text="Save", command=self.save_diagram)
        save_btn.pack(side=tk.LEFT, padx=2)
        
        load_btn = ttk.Button(toolbar, text="Load", command=self.load_diagram)
        load_btn.pack(side=tk.LEFT, padx=2)
        
        export_btn = ttk.Button(toolbar, text="Export SVG", command=self.export_svg)
        export_btn.pack(side=tk.LEFT, padx=2)
        
        export_d2_btn = ttk.Button(toolbar, text="Export D2", command=self.export_d2)
        export_d2_btn.pack(side=tk.LEFT, padx=2)
        
    def create_left_panel(self):
        left_frame = ttk.Frame(self.main_frame, width=250)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=5)
        left_frame.pack_propagate(False)
        
        # Properties panel
        props_label = ttk.LabelFrame(left_frame, text="Properties")
        props_label.pack(fill=tk.BOTH, expand=True, pady=(0, 5))
        
        self.props_frame = ttk.Frame(props_label)
        self.props_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.props_content = ttk.Label(self.props_frame, text="Select an element\nto view properties")
        self.props_content.pack(pady=20)
        
        # Elements list
        elements_label = ttk.LabelFrame(left_frame, text="Elements")
        elements_label.pack(fill=tk.BOTH, expand=True)
        
        self.elements_tree = ttk.Treeview(elements_label, columns=("type",), height=10)
        self.elements_tree.heading("#0", text="Name")
        self.elements_tree.heading("type", text="Type")
        self.elements_tree.column("#0", width=120)
        self.elements_tree.column("type", width=80)
        self.elements_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.elements_tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        
    def create_canvas(self):
        canvas_frame = ttk.Frame(self.main_frame)
        canvas_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Scrollbars
        h_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        
        v_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Canvas
        self.canvas = tk.Canvas(canvas_frame, bg="white", 
                               xscrollcommand=h_scroll.set,
                               yscrollcommand=v_scroll.set,
                               scrollregion=(0, 0, 2000, 1500))
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        h_scroll.config(command=self.canvas.xview)
        v_scroll.config(command=self.canvas.yview)
        
        # Draw grid
        self.draw_grid()
        
    def create_status_bar(self):
        self.status_var = tk.StringVar(value="Ready. Select a tool to begin.")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
    def create_tooltip(self, widget, text):
        def show_tooltip(event):
            tooltip = tk.Toplevel(widget)
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")
            label = ttk.Label(tooltip, text=text, background="#FFFFE0", relief=tk.SOLID)
            label.pack()
            widget.tooltip = tooltip
            widget.after(2000, lambda: tooltip.destroy() if hasattr(widget, 'tooltip') else None)
            
        def hide_tooltip(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
                
        widget.bind("<Enter>", show_tooltip)
        widget.bind("<Leave>", hide_tooltip)
        
    def draw_grid(self):
        # Draw light grid lines
        for i in range(0, 2000, 20):
            self.canvas.create_line(i, 0, i, 1500, fill="#f0f0f0", tags="grid")
            self.canvas.create_line(0, i, 2000, i, fill="#f0f0f0", tags="grid")
        self.canvas.tag_lower("grid")
        
    def bind_events(self):
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Double-Button-1>", self.on_canvas_double_click)
        self.root.bind("<Delete>", lambda e: self.delete_selected())
        self.root.bind("<Escape>", self.cancel_operation)
        self.root.bind("<Control-z>", lambda e: self.undo())
        self.root.bind("<Control-Z>", lambda e: self.undo())
        self.root.bind("<Control-y>", lambda e: self.redo())
        self.root.bind("<Control-Y>", lambda e: self.redo())
        self.root.bind("<Control-Shift-z>", lambda e: self.redo())
        self.root.bind("<Control-Shift-Z>", lambda e: self.redo())
        
    def generate_id(self) -> str:
        self.id_counter += 1
        return f"elem_{self.id_counter}"
    
    def get_next_y(self) -> int:
        """Get the next Y position for a new interaction."""
        y = self.next_interaction_y
        self.next_interaction_y += 60
        return y
    
    def recalculate_next_y(self):
        """Recalculate next Y based on existing elements."""
        max_y = 120
        for msg in self.messages.values():
            max_y = max(max_y, msg.y + 60)
        for act in self.activations.values():
            max_y = max(max_y, act.end_y + 20)
        self.next_interaction_y = max_y
        
    def on_tool_change(self):
        tool = self.tool_var.get()
        self.current_tool = tool
        self.cancel_operation(None)
        
        messages = {
            "select": "Click to select elements, drag to move",
            "lifeline": "Click on canvas to add a lifeline",
            "interaction": "Click source lifeline, then target lifeline (target gets activation)",
            "self_call": "Click on a lifeline to add a self-call with activation"
        }
        self.status_var.set(messages.get(tool, "Ready"))
        
    def cancel_operation(self, event):
        self.interaction_state = None
        self.canvas.delete("temp")
        if event:
            self.status_var.set("Operation cancelled")
        
    def on_canvas_click(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        
        if self.current_tool == "select":
            self.handle_select(x, y)
        elif self.current_tool == "lifeline":
            self.add_lifeline(x, y)
        elif self.current_tool == "interaction":
            self.handle_interaction_creation(x, y)
        elif self.current_tool == "self_call":
            self.handle_self_call(x, y)
            
    def handle_select(self, x, y):
        # Find clicked item
        items = self.canvas.find_overlapping(x-3, y-3, x+3, y+3)
        
        # Filter out grid and temporary items
        items = [i for i in items if "grid" not in self.canvas.gettags(i) 
                 and "temp" not in self.canvas.gettags(i)]
        
        if items:
            item = items[-1]  # Topmost item
            if item in self.canvas_to_data:
                data_id, data_type = self.canvas_to_data[item]
                self.select_item(data_id, data_type)
                self.drag_data = {"x": x, "y": y, "item": (data_id, data_type)}
            else:
                self.deselect_all()
        else:
            self.deselect_all()
            
    def select_item(self, data_id: str, data_type: str):
        self.deselect_all()
        self.selected_item = data_id
        self.selected_type = data_type
        
        # Highlight selected item
        self.redraw()
        self.update_properties_panel()
        self.highlight_tree_item(data_id)
        
    def deselect_all(self):
        self.selected_item = None
        self.selected_type = None
        self.redraw()
        self.clear_properties_panel()
        
    def highlight_tree_item(self, data_id: str):
        for item in self.elements_tree.get_children():
            if self.elements_tree.item(item)["text"].startswith(data_id):
                self.elements_tree.selection_set(item)
                break
                
    def on_tree_select(self, event):
        selected = self.elements_tree.selection()
        if selected:
            item_text = self.elements_tree.item(selected[0])["text"]
            item_type = self.elements_tree.item(selected[0])["values"][0]
            # Extract ID from the text
            for data_id in list(self.lifelines.keys()) + list(self.activations.keys()) + list(self.messages.keys()):
                if item_text.startswith(data_id) or data_id in item_text:
                    self.select_item(data_id, item_type.lower())
                    break
                    
    def add_lifeline(self, x: int, y: int):
        name = simpledialog.askstring("Lifeline", "Enter lifeline name:", parent=self.root)
        if name:
            self.save_state()
            lifeline_id = self.generate_id()
            lifeline = Lifeline(id=lifeline_id, name=name, x=int(x - 50), y=50)
            self.lifelines[lifeline_id] = lifeline
            self.redraw()
            self.update_elements_list()
            self.status_var.set(f"Added lifeline: {name}")
            
    def handle_interaction_creation(self, x: int, y: int):
        """Handle creating an interaction (message + activation on target)."""
        lifeline = self.find_lifeline_at(x, y)
        
        if lifeline is None:
            self.status_var.set("Click on a lifeline to start interaction")
            return
            
        if self.interaction_state is None:
            # First click - source lifeline
            self.interaction_state = {"source": lifeline.id, "source_name": lifeline.name}
            self.status_var.set(f"Source: {lifeline.name}. Now click target lifeline (will get activation)")
            # Draw temporary indicator
            cx = lifeline.get_center_x()
            indicator_y = self.next_interaction_y
            self.canvas.create_oval(cx-6, indicator_y-6, cx+6, indicator_y+6, 
                                   fill="#4CAF50", outline="#2E7D32", width=2, tags="temp")
            self.canvas.create_text(cx, indicator_y - 20, text="Source", 
                                   fill="#2E7D32", font=("Arial", 9, "bold"), tags="temp")
        else:
            # Second click - target lifeline
            source_id = self.interaction_state["source"]
            
            if source_id == lifeline.id:
                self.status_var.set("Select a different lifeline as target (or use Self Call tool)")
                return
                
            # Ask for message text
            text = simpledialog.askstring("Message", "Enter message text:", parent=self.root)
            if text is None:
                self.cancel_operation(None)
                return
            
            self.save_state()
                
            # Get Y position for this interaction
            interaction_y = self.get_next_y()
            
            # Create the message
            msg_id = self.generate_id()
            message = Message(
                id=msg_id,
                source_lifeline_id=source_id,
                target_lifeline_id=lifeline.id,
                y=interaction_y,
                text=text
            )
            self.messages[msg_id] = message
            
            # Create activation box on target lifeline
            act_id = self.generate_id()
            activation = Activation(
                id=act_id,
                lifeline_id=lifeline.id,
                start_y=interaction_y - 5,
                end_y=interaction_y + 40
            )
            self.activations[act_id] = activation
            
            # Link message to activation
            message.target_activation_id = act_id
            
            self.redraw()
            self.update_elements_list()
            self.status_var.set(f"Added: {self.interaction_state['source_name']} → {lifeline.name}: {text}")
                
            self.interaction_state = None
            self.canvas.delete("temp")
            
    def handle_self_call(self, x: int, y: int):
        """Handle creating a self-call (message + activation on same lifeline)."""
        lifeline = self.find_lifeline_at(x, y)
        
        if lifeline is None:
            self.status_var.set("Click on a lifeline to add self-call")
            return
            
        text = simpledialog.askstring("Self Call", "Enter message text:", parent=self.root)
        if text:
            self.save_state()
            interaction_y = self.get_next_y()
            
            # Create self-referencing message
            msg_id = self.generate_id()
            message = Message(
                id=msg_id,
                source_lifeline_id=lifeline.id,
                target_lifeline_id=lifeline.id,
                y=interaction_y,
                text=text,
                message_type="self"
            )
            self.messages[msg_id] = message
            
            # Create activation box
            act_id = self.generate_id()
            activation = Activation(
                id=act_id,
                lifeline_id=lifeline.id,
                start_y=interaction_y - 5,
                end_y=interaction_y + 45
            )
            self.activations[act_id] = activation
            
            message.target_activation_id = act_id
            
            self.redraw()
            self.update_elements_list()
            self.status_var.set(f"Added self-call on {lifeline.name}: {text}")
            
    def on_canvas_drag(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        
        if self.current_tool == "select" and self.drag_data["item"]:
            # Save state at the start of drag
            if not self.drag_started:
                self.save_state()
                self.drag_started = True
                
            dx = x - self.drag_data["x"]
            dy = y - self.drag_data["y"]
            data_id, data_type = self.drag_data["item"]
            
            if data_type == "lifeline" and data_id in self.lifelines:
                lifeline = self.lifelines[data_id]
                lifeline.x += int(dx)
                self.drag_data["x"] = x
                self.drag_data["y"] = y
                self.redraw()
            elif data_type == "activation" and data_id in self.activations:
                activation = self.activations[data_id]
                activation.start_y += int(dy)
                activation.end_y += int(dy)
                self.drag_data["x"] = x
                self.drag_data["y"] = y
                self.redraw()
            elif data_type == "message" and data_id in self.messages:
                message = self.messages[data_id]
                message.y += int(dy)
                # Also move linked activation
                if message.target_activation_id and message.target_activation_id in self.activations:
                    act = self.activations[message.target_activation_id]
                    act.start_y += int(dy)
                    act.end_y += int(dy)
                self.drag_data["x"] = x
                self.drag_data["y"] = y
                self.redraw()
                
    def on_canvas_release(self, event):
        self.drag_data = {"x": 0, "y": 0, "item": None}
        self.drag_started = False
        self.recalculate_next_y()
        
    def on_canvas_double_click(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        
        # Find clicked item
        items = self.canvas.find_overlapping(x-3, y-3, x+3, y+3)
        items = [i for i in items if "grid" not in self.canvas.gettags(i)]
        
        if items:
            item = items[-1]
            if item in self.canvas_to_data:
                data_id, data_type = self.canvas_to_data[item]
                self.edit_item(data_id, data_type)
                
    def edit_item(self, data_id: str, data_type: str):
        if data_type == "lifeline" and data_id in self.lifelines:
            lifeline = self.lifelines[data_id]
            new_name = simpledialog.askstring("Edit Lifeline", "Enter new name:", 
                                              initialvalue=lifeline.name, parent=self.root)
            if new_name and new_name != lifeline.name:
                self.save_state()
                lifeline.name = new_name
                self.redraw()
                self.update_elements_list()
        elif data_type == "message" and data_id in self.messages:
            message = self.messages[data_id]
            new_text = simpledialog.askstring("Edit Message", "Enter new text:", 
                                              initialvalue=message.text, parent=self.root)
            if new_text is not None and new_text != message.text:
                self.save_state()
                message.text = new_text
                self.redraw()
                self.update_elements_list()
                
    def find_lifeline_at(self, x: int, y: int) -> Optional[Lifeline]:
        for lifeline in self.lifelines.values():
            # Check if within lifeline box or its vertical line
            cx = lifeline.get_center_x()
            if lifeline.x <= x <= lifeline.x + lifeline.width:
                if lifeline.y <= y <= lifeline.y + lifeline.height:
                    return lifeline
            # Check vertical line (within 20px of center)
            if abs(x - cx) <= 20 and y >= lifeline.get_line_start_y():
                return lifeline
        return None
        
    def delete_selected(self):
        if self.selected_item is None:
            return
        
        self.save_state()
            
        if self.selected_type == "lifeline":
            # Also delete associated activations and messages
            if self.selected_item in self.lifelines:
                del self.lifelines[self.selected_item]
                # Remove associated activations
                to_remove = [a_id for a_id, a in self.activations.items() 
                            if a.lifeline_id == self.selected_item]
                for a_id in to_remove:
                    del self.activations[a_id]
                # Remove associated messages
                to_remove = [m_id for m_id, m in self.messages.items() 
                            if m.source_lifeline_id == self.selected_item 
                            or m.target_lifeline_id == self.selected_item]
                for m_id in to_remove:
                    del self.messages[m_id]
        elif self.selected_type == "activation":
            if self.selected_item in self.activations:
                # Also remove the linked message
                to_remove = [m_id for m_id, m in self.messages.items() 
                            if m.target_activation_id == self.selected_item]
                for m_id in to_remove:
                    del self.messages[m_id]
                del self.activations[self.selected_item]
        elif self.selected_type == "message":
            if self.selected_item in self.messages:
                msg = self.messages[self.selected_item]
                # Also remove linked activation
                if msg.target_activation_id and msg.target_activation_id in self.activations:
                    del self.activations[msg.target_activation_id]
                del self.messages[self.selected_item]
                
        self.selected_item = None
        self.selected_type = None
        self.redraw()
        self.update_elements_list()
        self.clear_properties_panel()
        self.recalculate_next_y()
        self.status_var.set("Deleted selected element")
        
    def clear_all(self):
        if messagebox.askyesno("Clear All", "Are you sure you want to clear all elements?"):
            self.save_state()
            self.lifelines.clear()
            self.activations.clear()
            self.messages.clear()
            self.selected_item = None
            self.selected_type = None
            self.next_interaction_y = 120
            self.redraw()
            self.update_elements_list()
            self.clear_properties_panel()
            self.status_var.set("Cleared all elements")
            
    def redraw(self):
        # Clear canvas except grid
        self.canvas.delete("element")
        self.canvas_to_data.clear()
        
        # Calculate max Y for lifelines
        max_y = 400
        for msg in self.messages.values():
            max_y = max(max_y, msg.y + 100)
        for act in self.activations.values():
            max_y = max(max_y, act.end_y + 100)
            
        # Draw lifelines (boxes and dashed lines)
        for lifeline in self.lifelines.values():
            self.draw_lifeline(lifeline, max_y)
            
        # Draw activations
        for activation in self.activations.values():
            self.draw_activation(activation)
            
        # Draw messages
        for message in self.messages.values():
            self.draw_message(message)
            
    def draw_lifeline(self, lifeline: Lifeline, max_y: int):
        is_selected = (self.selected_item == lifeline.id and self.selected_type == "lifeline")
        
        # Draw box
        outline_color = "#FF5722" if is_selected else lifeline.border_color
        outline_width = 3 if is_selected else 2
        
        box = self.canvas.create_rectangle(
            lifeline.x, lifeline.y,
            lifeline.x + lifeline.width, lifeline.y + lifeline.height,
            fill=lifeline.color, outline=outline_color, width=outline_width,
            tags="element"
        )
        self.canvas_to_data[box] = (lifeline.id, "lifeline")
        
        # Draw name
        text = self.canvas.create_text(
            lifeline.get_center_x(), lifeline.y + lifeline.height // 2,
            text=lifeline.name, font=("Arial", 10, "bold"),
            tags="element"
        )
        self.canvas_to_data[text] = (lifeline.id, "lifeline")
        
        # Draw dashed vertical line
        cx = lifeline.get_center_x()
        line_start = lifeline.get_line_start_y()
        line = self.canvas.create_line(
            cx, line_start, cx, max_y,
            dash=(5, 3), fill="#666666", tags="element"
        )
        self.canvas_to_data[line] = (lifeline.id, "lifeline")
        
    def draw_activation(self, activation: Activation):
        if activation.lifeline_id not in self.lifelines:
            return
            
        lifeline = self.lifelines[activation.lifeline_id]
        is_selected = (self.selected_item == activation.id and self.selected_type == "activation")
        
        cx = lifeline.get_center_x()
        outline_color = "#FF5722" if is_selected else activation.border_color
        outline_width = 3 if is_selected else 1
        
        rect = self.canvas.create_rectangle(
            cx - activation.width // 2, activation.start_y,
            cx + activation.width // 2, activation.end_y,
            fill=activation.color, outline=outline_color, width=outline_width,
            tags="element"
        )
        self.canvas_to_data[rect] = (activation.id, "activation")
        
    def draw_message(self, message: Message):
        if message.source_lifeline_id not in self.lifelines:
            return
        if message.target_lifeline_id not in self.lifelines:
            return
            
        source = self.lifelines[message.source_lifeline_id]
        target = self.lifelines[message.target_lifeline_id]
        
        is_selected = (self.selected_item == message.id and self.selected_type == "message")
        line_color = "#FF5722" if is_selected else "#333333"
        line_width = 2 if is_selected else 1
        
        source_x = source.get_center_x()
        target_x = target.get_center_x()
        
        # Adjust for activation boxes
        source_x = self.adjust_for_activation(source.id, source_x, message.y, "right" if target_x > source_x else "left")
        
        if message.message_type == "self":
            # Self-referencing message (loop back)
            self.draw_self_message(message, source_x, line_color, line_width)
        else:
            target_x = self.adjust_for_activation(target.id, target_x, message.y, "left" if target_x > source_x else "right")
            
            # Draw line
            dash = (5, 3) if message.message_type == "return" else None
            line = self.canvas.create_line(
                source_x, message.y, target_x, message.y,
                fill=line_color, width=line_width, dash=dash, tags="element"
            )
            self.canvas_to_data[line] = (message.id, "message")
            
            # Draw arrowhead
            self.draw_arrowhead(target_x, message.y, source_x > target_x, 
                               message.message_type, line_color)
            
            # Draw text
            mid_x = (source_x + target_x) // 2
            text = self.canvas.create_text(
                mid_x, message.y - 12,
                text=message.text, font=("Arial", 9),
                fill=line_color, tags="element"
            )
            self.canvas_to_data[text] = (message.id, "message")
            
    def draw_self_message(self, message: Message, x: int, color: str, width: int):
        y = message.y
        loop_width = 40
        loop_height = 30
        
        # Adjust x to be at the edge of activation if present
        x = self.adjust_for_activation(message.source_lifeline_id, x, y, "right")
        
        # Draw the self-referencing loop
        points = [
            x, y,  # Start
            x + loop_width, y,  # Go right
            x + loop_width, y + loop_height,  # Go down
            x, y + loop_height  # Come back
        ]
        
        line = self.canvas.create_line(
            points, fill=color, width=width, tags="element"
        )
        self.canvas_to_data[line] = (message.id, "message")
        
        # Arrowhead pointing left at the end
        arrow_size = 8
        self.canvas.create_polygon(
            x, y + loop_height,
            x + arrow_size, y + loop_height - arrow_size//2,
            x + arrow_size, y + loop_height + arrow_size//2,
            fill=color, tags="element"
        )
        
        # Text
        text = self.canvas.create_text(
            x + loop_width + 5, y + loop_height // 2,
            text=message.text, font=("Arial", 9), anchor=tk.W,
            fill=color, tags="element"
        )
        self.canvas_to_data[text] = (message.id, "message")
        
    def adjust_for_activation(self, lifeline_id: str, x: int, y: int, side: str) -> int:
        for activation in self.activations.values():
            if activation.lifeline_id == lifeline_id:
                if activation.start_y <= y <= activation.end_y:
                    if side == "right":
                        return x + activation.width // 2
                    else:
                        return x - activation.width // 2
        return x
        
    def draw_arrowhead(self, x: int, y: int, pointing_right: bool, 
                       msg_type: str, color: str):
        size = 10
        dx = size if pointing_right else -size
        
        if msg_type == "async":
            # Open arrowhead (two lines)
            self.canvas.create_line(
                x, y, x + dx, y - size // 2,
                fill=color, width=2, tags="element"
            )
            self.canvas.create_line(
                x, y, x + dx, y + size // 2,
                fill=color, width=2, tags="element"
            )
        else:
            # Filled arrowhead
            points = [
                x, y,
                x + dx, y - size // 2,
                x + dx, y + size // 2
            ]
            self.canvas.create_polygon(points, fill=color, tags="element")
            
    def update_elements_list(self):
        # Clear tree
        for item in self.elements_tree.get_children():
            self.elements_tree.delete(item)
            
        # Add lifelines
        for lifeline in self.lifelines.values():
            self.elements_tree.insert("", tk.END, text=f"{lifeline.name}", 
                                      values=("Lifeline",))
            
        # Add messages (with their activations implied)
        for message in self.messages.values():
            source_name = self.lifelines.get(message.source_lifeline_id, 
                                             Lifeline("", "?", 0)).name
            target_name = self.lifelines.get(message.target_lifeline_id, 
                                             Lifeline("", "?", 0)).name
            if message.message_type == "self":
                display = f"{message.text or '(self)'} [{source_name}]"
            else:
                display = f"{message.text or '→'} [{source_name}→{target_name}]"
            self.elements_tree.insert("", tk.END, 
                                      text=display, 
                                      values=("Interaction",))
            
    def update_properties_panel(self):
        # Clear current content
        for widget in self.props_frame.winfo_children():
            widget.destroy()
            
        if self.selected_item is None:
            ttk.Label(self.props_frame, text="Select an element\nto view properties").pack(pady=20)
            return
            
        if self.selected_type == "lifeline" and self.selected_item in self.lifelines:
            lifeline = self.lifelines[self.selected_item]
            self.show_lifeline_properties(lifeline)
        elif self.selected_type == "activation" and self.selected_item in self.activations:
            activation = self.activations[self.selected_item]
            self.show_activation_properties(activation)
        elif self.selected_type == "message" and self.selected_item in self.messages:
            message = self.messages[self.selected_item]
            self.show_message_properties(message)
            
    def show_lifeline_properties(self, lifeline: Lifeline):
        ttk.Label(self.props_frame, text="Lifeline", font=("Arial", 11, "bold")).pack(pady=(0, 10))
        
        # Name
        ttk.Label(self.props_frame, text="Name:").pack(anchor=tk.W)
        name_var = tk.StringVar(value=lifeline.name)
        name_entry = ttk.Entry(self.props_frame, textvariable=name_var)
        name_entry.pack(fill=tk.X, pady=(0, 10))
        
        def update_name(*args):
            lifeline.name = name_var.get()
            self.redraw()
            self.update_elements_list()
        name_var.trace("w", update_name)
        
        # Position
        ttk.Label(self.props_frame, text=f"Position: ({lifeline.x}, {lifeline.y})").pack(anchor=tk.W)
        
        # Color picker
        def pick_color():
            color = colorchooser.askcolor(lifeline.color, title="Choose fill color")
            if color[1]:
                self.save_state()
                lifeline.color = color[1]
                self.redraw()
                
        ttk.Button(self.props_frame, text="Change Color", command=pick_color).pack(pady=10)
        
    def show_activation_properties(self, activation: Activation):
        ttk.Label(self.props_frame, text="Activation", font=("Arial", 11, "bold")).pack(pady=(0, 10))
        
        lifeline_name = self.lifelines.get(activation.lifeline_id, 
                                           Lifeline("", "?", 0)).name
        ttk.Label(self.props_frame, text=f"Lifeline: {lifeline_name}").pack(anchor=tk.W)
        ttk.Label(self.props_frame, text=f"Start Y: {activation.start_y}").pack(anchor=tk.W)
        ttk.Label(self.props_frame, text=f"End Y: {activation.end_y}").pack(anchor=tk.W)
        ttk.Label(self.props_frame, text=f"Height: {activation.end_y - activation.start_y}").pack(anchor=tk.W)
        
        # Height adjustment
        ttk.Label(self.props_frame, text="\nAdjust Height:").pack(anchor=tk.W)
        
        def increase_height():
            self.save_state()
            activation.end_y += 20
            self.redraw()
            self.update_properties_panel()
            
        def decrease_height():
            if activation.end_y - activation.start_y > 30:
                self.save_state()
                activation.end_y -= 20
                self.redraw()
                self.update_properties_panel()
        
        btn_frame = ttk.Frame(self.props_frame)
        btn_frame.pack(fill=tk.X, pady=5)
        ttk.Button(btn_frame, text="+ Taller", command=increase_height).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="- Shorter", command=decrease_height).pack(side=tk.LEFT, padx=2)
        
        # Color picker
        def pick_color():
            color = colorchooser.askcolor(activation.color, title="Choose fill color")
            if color[1]:
                self.save_state()
                activation.color = color[1]
                self.redraw()
                
        ttk.Button(self.props_frame, text="Change Color", command=pick_color).pack(pady=10)
        
    def show_message_properties(self, message: Message):
        ttk.Label(self.props_frame, text="Message", font=("Arial", 11, "bold")).pack(pady=(0, 10))
        
        # Text
        ttk.Label(self.props_frame, text="Text:").pack(anchor=tk.W)
        text_var = tk.StringVar(value=message.text)
        text_entry = ttk.Entry(self.props_frame, textvariable=text_var)
        text_entry.pack(fill=tk.X, pady=(0, 10))
        
        def update_text(*args):
            message.text = text_var.get()
            self.redraw()
            self.update_elements_list()
        text_var.trace("w", update_text)
        
        # Source/Target
        source_name = self.lifelines.get(message.source_lifeline_id, 
                                         Lifeline("", "?", 0)).name
        target_name = self.lifelines.get(message.target_lifeline_id, 
                                         Lifeline("", "?", 0)).name
        ttk.Label(self.props_frame, text=f"From: {source_name}").pack(anchor=tk.W)
        ttk.Label(self.props_frame, text=f"To: {target_name}").pack(anchor=tk.W)
        
        # Message type
        if message.source_lifeline_id != message.target_lifeline_id:
            ttk.Label(self.props_frame, text="\nArrow Style:").pack(anchor=tk.W)
            type_var = tk.StringVar(value=message.message_type)
            types = [("Synchronous (solid)", "sync"), 
                     ("Asynchronous (open)", "async"), 
                     ("Return (dashed)", "return")]
            
            for text, value in types:
                ttk.Radiobutton(self.props_frame, text=text, variable=type_var, 
                               value=value).pack(anchor=tk.W)
                               
            def update_type(*args):
                if message.message_type != type_var.get():
                    self.save_state()
                    message.message_type = type_var.get()
                    self.redraw()
            type_var.trace("w", update_type)
        else:
            ttk.Label(self.props_frame, text="\nType: Self-Call").pack(anchor=tk.W)
        
        # Link to activation
        if message.target_activation_id:
            ttk.Label(self.props_frame, text=f"\nLinked Activation: Yes").pack(anchor=tk.W)
            
    def clear_properties_panel(self):
        for widget in self.props_frame.winfo_children():
            widget.destroy()
        ttk.Label(self.props_frame, text="Select an element\nto view properties").pack(pady=20)
        
    def save_diagram(self):
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Save Diagram"
        )
        if filename:
            data = {
                "lifelines": {k: asdict(v) for k, v in self.lifelines.items()},
                "activations": {k: asdict(v) for k, v in self.activations.items()},
                "messages": {k: asdict(v) for k, v in self.messages.items()},
                "id_counter": self.id_counter,
                "next_interaction_y": self.next_interaction_y
            }
            with open(filename, "w") as f:
                json.dump(data, f, indent=2)
            self.status_var.set(f"Saved to {filename}")
            
    def load_diagram(self):
        filename = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Load Diagram"
        )
        if filename:
            try:
                with open(filename, "r") as f:
                    data = json.load(f)
                    
                self.lifelines = {k: Lifeline(**v) for k, v in data.get("lifelines", {}).items()}
                self.activations = {k: Activation(**v) for k, v in data.get("activations", {}).items()}
                self.messages = {k: Message(**v) for k, v in data.get("messages", {}).items()}
                self.id_counter = data.get("id_counter", 0)
                self.next_interaction_y = data.get("next_interaction_y", 120)
                
                self.selected_item = None
                self.selected_type = None
                self.redraw()
                self.update_elements_list()
                self.clear_properties_panel()
                self.recalculate_next_y()
                self.status_var.set(f"Loaded from {filename}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load file: {e}")
                
    def export_svg(self):
        """Export the diagram as SVG."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".svg",
            filetypes=[("SVG files", "*.svg"), ("All files", "*.*")],
            title="Export as SVG"
        )
        if not filename:
            return
            
        # Calculate bounds
        min_x, min_y = float('inf'), float('inf')
        max_x, max_y = 0, 0
        
        for lifeline in self.lifelines.values():
            min_x = min(min_x, lifeline.x)
            max_x = max(max_x, lifeline.x + lifeline.width)
            min_y = min(min_y, lifeline.y)
            
        for activation in self.activations.values():
            max_y = max(max_y, activation.end_y)
            
        for message in self.messages.values():
            max_y = max(max_y, message.y + 50)
            
        if not self.lifelines:
            messagebox.showwarning("Export", "Nothing to export")
            return
            
        # Add padding
        padding = 30
        min_x -= padding
        min_y -= padding
        max_x += padding
        max_y += padding + 50
        
        width = max_x - min_x
        height = max_y - min_y
        
        # Start SVG
        svg_lines = [
            f'<?xml version="1.0" encoding="UTF-8"?>',
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{min_x} {min_y} {width} {height}">',
            f'  <style>',
            f'    .lifeline-box {{ stroke-width: 2; }}',
            f'    .lifeline-name {{ font-family: Arial, sans-serif; font-size: 12px; font-weight: bold; text-anchor: middle; }}',
            f'    .lifeline-line {{ stroke: #666666; stroke-width: 1; stroke-dasharray: 5,3; }}',
            f'    .activation {{ stroke-width: 1; }}',
            f'    .message-line {{ stroke-width: 1; }}',
            f'    .message-text {{ font-family: Arial, sans-serif; font-size: 10px; text-anchor: middle; }}',
            f'  </style>',
            f'  <rect x="{min_x}" y="{min_y}" width="{width}" height="{height}" fill="white"/>',
        ]
        
        # Calculate max_y for lifeline lines
        line_max_y = max_y - padding
        
        # Draw lifelines
        for lifeline in self.lifelines.values():
            cx = lifeline.get_center_x()
            line_start_y = lifeline.get_line_start_y()
            
            # Dashed line
            svg_lines.append(f'  <line x1="{cx}" y1="{line_start_y}" x2="{cx}" y2="{line_max_y}" class="lifeline-line"/>')
            
            # Box
            svg_lines.append(f'  <rect x="{lifeline.x}" y="{lifeline.y}" width="{lifeline.width}" height="{lifeline.height}" fill="{lifeline.color}" stroke="{lifeline.border_color}" class="lifeline-box"/>')
            
            # Name
            text_y = lifeline.y + lifeline.height // 2 + 4
            svg_lines.append(f'  <text x="{cx}" y="{text_y}" class="lifeline-name">{self._escape_xml(lifeline.name)}</text>')
        
        # Draw activations
        for activation in self.activations.values():
            if activation.lifeline_id not in self.lifelines:
                continue
            lifeline = self.lifelines[activation.lifeline_id]
            cx = lifeline.get_center_x()
            x = cx - activation.width // 2
            svg_lines.append(f'  <rect x="{x}" y="{activation.start_y}" width="{activation.width}" height="{activation.end_y - activation.start_y}" fill="{activation.color}" stroke="{activation.border_color}" class="activation"/>')
        
        # Draw messages
        for message in self.messages.values():
            if message.source_lifeline_id not in self.lifelines or message.target_lifeline_id not in self.lifelines:
                continue
                
            source = self.lifelines[message.source_lifeline_id]
            target = self.lifelines[message.target_lifeline_id]
            
            source_x = source.get_center_x()
            target_x = target.get_center_x()
            
            # Adjust for activations
            source_x = self.adjust_for_activation(source.id, source_x, message.y, "right" if target_x > source_x else "left")
            
            if message.message_type == "self":
                # Self message
                x = self.adjust_for_activation(message.source_lifeline_id, source_x, message.y, "right")
                loop_width = 40
                loop_height = 30
                
                svg_lines.append(f'  <path d="M {x} {message.y} L {x + loop_width} {message.y} L {x + loop_width} {message.y + loop_height} L {x} {message.y + loop_height}" fill="none" stroke="#333333" class="message-line"/>')
                
                # Arrowhead
                svg_lines.append(f'  <polygon points="{x},{message.y + loop_height} {x+8},{message.y + loop_height - 4} {x+8},{message.y + loop_height + 4}" fill="#333333"/>')
                
                # Text
                svg_lines.append(f'  <text x="{x + loop_width + 5}" y="{message.y + loop_height // 2 + 4}" class="message-text" text-anchor="start">{self._escape_xml(message.text)}</text>')
            else:
                target_x = self.adjust_for_activation(target.id, target_x, message.y, "left" if target_x > source_x else "right")
                
                # Line style
                dash = ' stroke-dasharray="5,3"' if message.message_type == "return" else ""
                svg_lines.append(f'  <line x1="{source_x}" y1="{message.y}" x2="{target_x}" y2="{message.y}" stroke="#333333"{dash} class="message-line"/>')
                
                # Arrowhead
                pointing_right = target_x > source_x
                if message.message_type == "async":
                    # Open arrowhead
                    if pointing_right:
                        svg_lines.append(f'  <path d="M {target_x} {message.y} L {target_x - 10} {message.y - 5} M {target_x} {message.y} L {target_x - 10} {message.y + 5}" fill="none" stroke="#333333" stroke-width="2"/>')
                    else:
                        svg_lines.append(f'  <path d="M {target_x} {message.y} L {target_x + 10} {message.y - 5} M {target_x} {message.y} L {target_x + 10} {message.y + 5}" fill="none" stroke="#333333" stroke-width="2"/>')
                else:
                    # Filled arrowhead
                    if pointing_right:
                        svg_lines.append(f'  <polygon points="{target_x},{message.y} {target_x - 10},{message.y - 5} {target_x - 10},{message.y + 5}" fill="#333333"/>')
                    else:
                        svg_lines.append(f'  <polygon points="{target_x},{message.y} {target_x + 10},{message.y - 5} {target_x + 10},{message.y + 5}" fill="#333333"/>')
                
                # Text
                mid_x = (source_x + target_x) // 2
                svg_lines.append(f'  <text x="{mid_x}" y="{message.y - 8}" class="message-text">{self._escape_xml(message.text)}</text>')
        
        svg_lines.append('</svg>')
        
        # Write file
        with open(filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(svg_lines))
            
        self.status_var.set(f"Exported SVG to {filename}")
        
    def _escape_xml(self, text: str) -> str:
        """Escape special XML characters."""
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&apos;"))
        
    def export_d2(self):
        """Export the diagram as D2 language."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".d2",
            filetypes=[("D2 files", "*.d2"), ("All files", "*.*")],
            title="Export as D2"
        )
        if not filename:
            return
            
        if not self.lifelines:
            messagebox.showwarning("Export", "Nothing to export")
            return
        
        d2_lines = [
            "# UML Sequence Diagram",
            "# Generated by Sequence Diagram Editor",
            "",
            "shape: sequence_diagram",
            ""
        ]
        
        # Create a mapping of lifeline IDs to clean names for D2
        lifeline_names = {}
        for lifeline in self.lifelines.values():
            # Create a valid D2 identifier
            clean_name = lifeline.name.replace(" ", "_").replace("-", "_")
            # Ensure uniqueness
            base_name = clean_name
            counter = 1
            while clean_name in lifeline_names.values():
                clean_name = f"{base_name}_{counter}"
                counter += 1
            lifeline_names[lifeline.id] = clean_name
            
            # Add lifeline declaration with display name if different
            if clean_name != lifeline.name:
                d2_lines.append(f"{clean_name}: {lifeline.name}")
            else:
                d2_lines.append(f"{clean_name}")
        
        d2_lines.append("")
        
        # Sort messages by Y position to maintain order
        sorted_messages = sorted(self.messages.values(), key=lambda m: m.y)
        
        for message in sorted_messages:
            if message.source_lifeline_id not in lifeline_names:
                continue
            if message.target_lifeline_id not in lifeline_names:
                continue
                
            source_name = lifeline_names[message.source_lifeline_id]
            target_name = lifeline_names[message.target_lifeline_id]
            
            # Determine arrow style
            if message.message_type == "return":
                arrow = "-->"
            elif message.message_type == "async":
                arrow = "->"
            else:  # sync or self
                arrow = "->"
            
            # Message text
            msg_text = message.text if message.text else ""
            
            if message.message_type == "self":
                # Self-referencing message
                d2_lines.append(f"{source_name} {arrow} {source_name}: {msg_text}")
            else:
                d2_lines.append(f"{source_name} {arrow} {target_name}: {msg_text}")
        
        # Write file
        with open(filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(d2_lines))
            
        self.status_var.set(f"Exported D2 to {filename}")


def main():
    root = tk.Tk()
    app = SequenceDiagramEditor(root)
    root.mainloop()


if __name__ == "__main__":
    main()