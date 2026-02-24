from dotenv import load_dotenv
import os
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

from typing_extensions import TypedDict
from typing import Annotated
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

google_api_key = os.getenv("GOOGLE_API_KEY")

# Initialize Gemini model
llm = ChatGoogleGenerativeAI(
    model="gemini-2.0-flash",
    google_api_key=google_api_key
)

class State(TypedDict):
    messages: Annotated[list, add_messages]

def chatbot(state: State) -> State:
    return {"messages":[llm.invoke(state["messages"])] }

builder = StateGraph(State)
builder.add_node("chatbot_node", chatbot)

builder.add_edge(START, "chatbot_node")
builder.add_edge("chatbot_node", END)

graph = builder.compile()

message = {"role":"user", "content":"who walked on the moon for the first time? print only the name"}
response = graph.invoke({"messages":[message]})
response["messages"]

# Run a query
#response = llm.invoke("Who was the first person to walk on the moon?")
print(response["messages"])

state = None
while True:
    in_message = input("You: ")
    if in_message.lower() in {"quit", "exit"}:
        break
    if state is None:
        state: State = {
            "messages": [{"role":"user", "content": in_message}]
        }
    else:
        state["messages"].append({"role": "user", "content": in_message})
    
    state = graph.invoke(state)
    print("Bot:", state["messages"][-1].content)