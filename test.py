import os
os.environ["TOGETHER_API_KEY"] = "6fdb42ef99b431fae9129c358de43c6844bbd2d7abe8ac0f18a374f44879cd02"

from langchain_together import ChatTogether

llm = ChatTogether(
    model="mistralai/Mixtral-8x7B-Instruct-v0.1",  # Serverless model
    temperature=0.7
)

try:
    response = llm.invoke("Hello, how are you?")
    print(response.content)
except Exception as e:
    print(f"Error: {e}")