import sqlite3
import json
from datetime import datetime
from openai import OpenAI
import streamlit as st

# --- CONFIGURATION ---
# REPLACE THIS WITH YOUR ACTUAL API KEY
API_KEY = st.secrets["OPENAI_API_KEY"]
client = OpenAI(api_key=API_KEY)

# --- PART 1: DATABASE (The "Memory") ---
def init_db():
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS tasks
                 (id INTEGER PRIMARY KEY, title TEXT, status TEXT, created_at TEXT)''')
    conn.commit()
    conn.close()

def add_task(title):
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute("INSERT INTO tasks (title, status, created_at) VALUES (?, ?, ?)", 
              (title, "incomplete", str(datetime.now())))
    conn.commit()
    conn.close()
    return json.dumps({"status": "success", "message": f"Task '{title}' added."})

def get_tasks():
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute("SELECT * FROM tasks WHERE status='incomplete'")
    rows = c.fetchall()
    conn.close()
    if not rows:
        return "The todo list is empty."
    return "\n".join([f"{row[0]}. {row[1]}" for row in rows])

def delete_task(task_content):
    conn = sqlite3.connect("todo.db")
    c = conn.cursor()
    c.execute("DELETE FROM tasks WHERE title LIKE ?", (f"%{task_content}%",))
    deleted_count = c.rowcount
    conn.commit()
    conn.close()

    if deleted_count > 0:
        return json.dumps({"status": "success", "messagee": f"deleted task matching '{task_content}',"})
    else:
        return json.dumps({"status": "failure", "message": f"Could not find a task with that name."})

# Initialize DB on startup
init_db()

# --- PART 2: AI BRAIN (The "Controller") ---
tools = [
    {
        "type": "function",
        "function": {
            "name": "add_task",
            "description": "Add a new task to the user's todo list.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "The content of the task (e.g., 'Buy Milk')"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_tasks",
            "description": "Get the current list of tasks.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_task",
            "description": "Delete a task based on its name or content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "The name of the task to delete"},
                },
                "required": ["title"],
            },
        },
    }
]

def ask_ai(user_message):
    messages = [{"role": "user", "content": user_message}]
    
    # First call to AI
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        tools=tools,
        tool_choice="auto" 
    )
    
    response_message = response.choices[0].message
    tool_calls = response_message.tool_calls

    # If AI decides to use a tool
    if tool_calls:
        messages.append(response_message) 
        
        for tool_call in tool_calls:
            function_name = tool_call.function.name
            function_args = json.loads(tool_call.function.arguments)
            
            if function_name == "add_task":
                function_response = add_task(function_args.get("title"))
            elif function_name == "get_tasks":
                function_response = get_tasks()
            elif function_name == "delete_task":
                function_response = delete_task(function_args.get("title"))
            else:
                function_response = "Error: Tool not found."
            
            messages.append(
                {
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": function_response,
                }
            )
            
        # Second call to AI (to get the final natural language answer)
        second_response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages
        )
        return second_response.choices[0].message.content
    
    return response_message.content

# --- PART 3: UI (The "View") ---
st.title("🤖 AI Task Manager")

# Sidebar for debugging
st.sidebar.header("Raw Database View")
if st.sidebar.button("Refresh Tasks"):
    st.sidebar.text(get_tasks())

# Chat History
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Input Box
if prompt := st.chat_input("What do you need to do?"):
    with st.chat_message("user"):
        st.markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        response = ask_ai(prompt)
        st.markdown(response)
    st.session_state.messages.append({"role": "assistant", "content": response})

    