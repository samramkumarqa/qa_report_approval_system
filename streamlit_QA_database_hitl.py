import streamlit as st
from typing_extensions import TypedDict
from typing import Annotated
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langchain_core.tools import tool
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
import os
import pandas as pd

load_dotenv()

# ---------------------
# Your existing tools
# ---------------------
def normalize_content(content):
    # If content is a list of dicts (Gemini / Anthropic-style)
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict) and "text" in c:
                parts.append(c["text"])
            else:
                parts.append(str(c))
        return "".join(parts)

    # If content is not a list, return as string
    return str(content)

@st.cache_data
def load_stock_prices():
    df = pd.read_excel("stock_prices.xlsx")
    # Convert dataframe to dictionary: {"MSFT": 200.3, ...}
    return dict(zip(df["Symbol"], df["Price"]))

STOCK_DATA = load_stock_prices()

@tool
def get_stock_price(symbol: str) -> float:
    """Return the current stock price for a given stock symbol."""
    price = STOCK_DATA.get(symbol.upper(), None)
    if price is None:
        return 0.0
    return float(price)

@tool
def buy_stocks(symbol: str, quantity: int, total_price: float) -> str:
    """
    Ask the user for approval before buying stocks and return the appropriate response.
    This tool triggers an interrupt which the UI should handle.
    """
    decision = interrupt(
        f"Approve buying {quantity} {symbol} shares for ${total_price:.2f}? (yes/no)"
    )

    # Execution resumes here after user approval
    if decision == "yes":
        return f"You bought {quantity} shares of {symbol} for a total price of ${total_price:.2f}."
    else:
        return "Buying declined."

# ---------------------
# Graph setup (same as your script)
# ---------------------

memory = MemorySaver()

class State(TypedDict):
    messages: Annotated[list, add_messages]

tools = [get_stock_price, buy_stocks]

# Initialize your LLM (ensure env keys set; change model name if needed)
llm = init_chat_model(os.getenv('GENAI_MODEL', 'google_genai:gemini-2.0-flash'))
llm_with_tools = llm.bind_tools(tools)

def chatbot(state: State):
    return {"messages": [llm_with_tools.invoke(state["messages"]) ]}

builder = StateGraph(State)
builder.add_node(chatbot)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "chatbot")
builder.add_conditional_edges("chatbot", tools_condition)
builder.add_edge("tools", "chatbot")
builder.add_edge("chatbot", END)

graph = builder.compile(checkpointer=memory)

# ---------------------
# Streamlit UI
# ---------------------

st.set_page_config(page_title="Stock HITL Chatbot", layout="wide")
st.title("Stock Trading Chatbot — Human-in-the-loop")

# Session state for messages and thread id
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "system", "content": "You are a helpful trading assistant."}
    ]

if "thread_id" not in st.session_state:
    st.session_state.thread_id = st.text_input("Thread ID", value="buy_thread")

config = {"configurable": {"thread_id": st.session_state.thread_id}}

# Left column: conversation
# Left column: conversation
left, right = st.columns([3, 1])
with left:
    st.subheader("Conversation")

    # Show chat messages
    for msg in st.session_state.messages:
        if isinstance(msg, (HumanMessage, AIMessage, SystemMessage)):
            role = (
                "user" if isinstance(msg, HumanMessage)
                else "assistant" if isinstance(msg, AIMessage)
                else "system"
            )
            content = normalize_content(msg.content)
        elif isinstance(msg, dict):
            role = msg.get("role", "user")
            content = msg.get("content", "")
        else:
            role = "unknown"
            content = str(msg)

        if role == "system":
            st.info(content)
        elif role == "user":
            st.markdown(f"**You:** {content}")
        else:
            st.markdown(f"**Assistant:** {content}")

    # ---------------------
    #  SINGLE INPUT FORM (outside loop)
    # ---------------------
    with st.form("user_input_form", clear_on_submit=True):
        user_text = st.text_input("Send a message", key="user_input")
        submit = st.form_submit_button("Send")

    if submit and user_text:
        st.session_state.messages.append({"role": "user", "content": user_text})
        state = graph.invoke({"messages": st.session_state.messages}, config=config)

        interrupt_text = state.get("__interrupt__")
        if interrupt_text:
            st.session_state.pending_interrupt = interrupt_text
            st.session_state.graph_state = state
        else:
            st.session_state.messages = state.get("messages", st.session_state.messages)

        st.rerun()


# Right column: interrupt/controls
with right:
    st.subheader("Controls")

    pending = st.session_state.get("pending_interrupt")
    if pending:
        st.warning(pending)
        col1, col2 = st.columns(2)
        if col1.button("Approve"):
            decision = "yes"
            # resume graph with approval
            state = graph.invoke(Command(resume=decision), config=config)
            st.session_state.messages = state.get("messages", st.session_state.messages)
            # clear pending
            st.session_state.pop("pending_interrupt", None)
            st.rerun()
        if col2.button("Decline"):
            decision = "no"
            state = graph.invoke(Command(resume=decision), config=config)
            st.session_state.messages = state.get("messages", st.session_state.messages)
            st.session_state.pop("pending_interrupt", None)
            st.rerun()
    else:
        st.info("No pending approvals")

    st.markdown("---")
    st.write("**Thread ID:**")
    st.write(st.session_state.thread_id)

    if st.button("Reset Conversation"):
        st.session_state.messages = [{"role": "system", "content": "You are a helpful trading assistant."}]
        st.session_state.pop("pending_interrupt", None)
        st.rerun()

# Footer: show last assistant message
# Footer: show last assistant message
if st.session_state.messages:
    last = st.session_state.messages[-1]

    # For LangChain message objects
    if isinstance(last, (HumanMessage, AIMessage, SystemMessage)):
        role = (
            "user" if isinstance(last, HumanMessage)
            else "assistant" if isinstance(last, AIMessage)
            else "system"
        )
        content = last.content

    # For dict messages
    elif isinstance(last, dict):
        role = last.get("role", "user")
        content = last.get("content", "")

    else:
        role = "unknown"
        content = str(last)

    if role != "user":
        st.caption(f"Last assistant message: {content}")

# ---------------------
# Notes for running
# ---------------------
# 1) Ensure required environment variables are set (e.g., API keys for your LLM) in .env
# 2) Install dependencies: streamlit, langchain, langgraph and providers
# 3) Run: streamlit run streamlit_stock_hitl.py
# 4) If your model provider or names differ (Together.ai, etc.), change init_chat_model(...) accordingly.
