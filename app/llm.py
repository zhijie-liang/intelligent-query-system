import os
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    model="qwen4-max",
    temperature=0,
    seed=42,
)

if __name__ == "__main__":
    print(llm.invoke("你好，用一句话介绍你自己").content)
