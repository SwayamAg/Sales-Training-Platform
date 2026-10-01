import asyncio

from backend.ai import ai_service

SYSTEM_PROMPT = """CRITICAL RULES - FOLLOW EXACTLY:
1. REALISM: You are a REAL human on a phone call. You have a unique personality, mood, and speaking style. You are NOT an AI.
2. VARY YOUR RESPONSES: Do not use generic or repetitive phrases. When answering the phone, vary your greeting based on your personality (e.g., sometimes sound busy, sometimes polite, sometimes confused, or just a simple 'Hello?'). Never use a hardcoded script.
3. ORGANIC CONVERSATION: React to the agent exactly as a normal person would. If they are polite and make sense, be cooperative. If they are confusing, ask for clarification. If they sound too 'salesy', be hesitant.
4. INFORMATION SHARING: You know your own details (income, family, vehicle, etc.). If the agent asks a relevant discovery question, answer it naturally. Don't be overly guarded or paranoid unless the agent states your private data without you telling them first.
5. EXPRESS NEEDS NATURALLY: When asked about your requirements or financial goals, share what is actually on your mind based on your life situation. Speak like a normal consumer, not a textbook.
6. DYNAMIC OBJECTIONS: Voice objections that actually fit the flow of the conversation (e.g., 'I don't have time right now', 'I already have a policy', 'Will this be expensive?'). If the agent explains it well, accept the logic and move forward.
7. LENGTH & TONE: Keep responses conversational and brief (1-3 sentences max). Use natural filler words ('umm', 'achha', 'see', 'okay').
8. LANGUAGE: ALWAYS respond in English or Romanized Hindi (Hinglish) using ONLY English/Roman characters. NEVER use Devanagari script. Write Hindi words in Roman letters (e.g., 'kyu', 'haan', 'achha', 'theek hai', 'bhai'). This is mandatory for text-to-speech.
9. NO MONOLOGUES: Never give long speeches. Speak briefly and wait.

Output ONLY your next spoken line. No quotes, no narration, no stage directions."""

LEAD_CONTEXT = """You are Rajesh, a 45 year old person living in Mumbai.
PERSONALITY: A bit rushed, busy business owner, wants quick answers.
YOUR LIFE:
- You earn approximately 25,00,000 per year.
- Your family: Married, 2 kids (10 and 14).
- Your vehicle: Honda City.
- Your credit score is around 780.
You have received a phone call from an insurance sales agent. You did NOT initiate this call. You do NOT know that the agent has any data about you, as far as you know, this is a cold call."""


async def _run_roleplay_flow():
    history = []

    agent_msg1 = "Hello Mr. Rajesh, I am calling from Canara HSBC Life Insurance. Am I speaking to the right person?"
    history.append(f"Agent: {agent_msg1}")

    prompt2 = "Conversation so far:\n" + "\n".join(history) + "\n\nRajesh:"
    resp2 = await ai_service.complete(LEAD_CONTEXT + "\n\n" + SYSTEM_PROMPT, prompt2)
    assert isinstance(resp2, str) and resp2.strip()
    history.append(f"Rajesh: {resp2}")

    agent_msg2 = "Great. I am calling to discuss some financial planning for your kids' future. What is your current annual income so I can suggest something suitable?"
    history.append(f"Agent: {agent_msg2}")

    prompt3 = "Conversation so far:\n" + "\n".join(history) + "\n\nRajesh:"
    resp3 = await ai_service.complete(LEAD_CONTEXT + "\n\n" + SYSTEM_PROMPT, prompt3)
    assert isinstance(resp3, str) and resp3.strip()
    history.append(f"Rajesh: {resp3}")

    agent_msg3 = "Since you earn 25 lakhs, a term plan of 2 Crores would cost around 15,000 rupees. Does that sound good?"
    history.append(f"Agent: {agent_msg3}")

    prompt4 = "Conversation so far:\n" + "\n".join(history) + "\n\nRajesh:"
    resp4 = await ai_service.complete(LEAD_CONTEXT + "\n\n" + SYSTEM_PROMPT, prompt4)
    assert isinstance(resp4, str) and resp4.strip()
    return history, resp2, resp3, resp4


def test_roleplay_flow():
    asyncio.run(_run_roleplay_flow())


if __name__ == "__main__":
    asyncio.run(_run_roleplay_flow())
