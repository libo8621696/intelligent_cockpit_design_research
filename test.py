"""连通性自检示例：凭据仅从环境变量读取，仓库不保存任何密钥。"""
import os

from openai import OpenAI

client = OpenAI(
    base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8000/v1"),
    api_key=os.environ["LLM_API_KEY"],
)

response = client.chat.completions.create(
        temperature=1,
        top_p=1,
        max_tokens=1024,
        frequency_penalty=0,
        presence_penalty=0,
        model="DeepSeek-V4.1-Flash",
        messages=[{"role":"user", "content":"你是什么模型?"}],
        )

print(response.choices[0].message.content)
