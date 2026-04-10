from dotenv import load_dotenv
import os

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")


def get_llm():
    try:
        llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash",
            google_api_key=GOOGLE_API_KEY,
            temperature=0
        )

        llm.invoke("ping")
        print("Using Gemini")
        return llm

    except Exception:
        print("Gemini failed → switching to Groq")

        return ChatGroq(
            model="llama-3.1-8b-instant",
            api_key=GROQ_API_KEY
        )


llm = get_llm()
print(llm.invoke("Say setup works").content)