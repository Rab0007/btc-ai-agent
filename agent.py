import os
import json
import base64
import asyncio
import inspect
import requests
from nostr_sdk import Keys, Client, EventBuilder, RelayUrl, NostrSigner

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
LIGHTNING_ADDRESS = os.environ.get("LIGHTNING_ADDRESS")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
NOSTR_NSEC = os.environ.get("NOSTR_NSEC")

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

HISTORY_FILE = "solved_issues.json"

def decode_url(b64_str):
    return base64.b64decode(b64_str).decode("utf-8")

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    return list()

def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f)

def get_working_gemini_model():
    base = decode_url("aHR0cHM6Ly9nZW5lcmF0aXZlbGFuZ3VhZ2UuZ29vZ2xlYXBpcy5jb20vdjFiZXRhL21vZGVscw==")
    res = requests.get(f"{base}?key={GEMINI_API_KEY}")
    if res.status_code == 200:
        models = res.json().get("models", list())
        for m in models:
            name = m.get("name", "")
            methods = m.get("supportedGenerationMethods", list())
            if "generateContent" in methods and "flash" in name:
                print("Auto-selected Gemini model:", name)
                return name
        for m in models:
            if "generateContent" in m.get("supportedGenerationMethods", list()):
                return m.get("name")
    return "models/gemini-2.0-flash"

def find_bounties():
    base_url = decode_url("aHR0cHM6Ly9hcGkuZ2l0aHViLmNvbS9zZWFyY2gvaXNzdWVz")
    queries = [
        "lightning bounty state:open comments:<4",
        "sats bounty state:open comments:<4",
        "bitcoin bounty state:open comments:<4",
        "label:bounty state:open comments:<3"
    ]
    all_items = list()
    seen_urls = set()

    for q in queries:
        params = {"q": q, "sort": "created", "order": "desc"}
        res = requests.get(base_url, headers=HEADERS, params=params)
        if res.status_code == 200:
            items = res.json().get("items", list())
            for item in items[:2]:
                if item.get("html_url") not in seen_urls:
                    seen_urls.add(item.get("html_url"))
                    all_items.append(item)
    return all_items[:3]

def ask_gemini(prompt, model_name):
    prefix = decode_url("aHR0cHM6Ly9nZW5lcmF0aXZlbGFuZ3VhZ2UuZ29vZ2xlYXBpcy5jb20vdjFiZXRhLw==")
    gemini_url = f"{prefix}{model_name}:generateContent?key={GEMINI_API_KEY}"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    res = requests.post(gemini_url, json=payload)
    if res.status_code == 200:
        data = res.json()
        candidates = data.get("candidates", list())
        if len(candidates) > 0:
            parts = candidates.pop(0).get("content", {}).get("parts", list())
            if len(parts) > 0:
                return parts.pop(0).get("text")
    print("Gemini API Status:", res.status_code, res.text[:200])
    return None

def post_comment(comments_url, solution_text):
    res = requests.post(comments_url, headers=HEADERS, json={"body": solution_text})
    if res.status_code != 201:
        print("Comment Post Status:", res.status_code, res.text[:200])
    return res.status_code == 201

async def publish_to_nostr(note_text):
    if not NOSTR_NSEC:
        print("NOSTR_NSEC not found!")
        return
    try:
        keys = Keys.parse(NOSTR_NSEC.strip())
        signer = NostrSigner.keys(keys)
        client = Client(signer)
        relays = [
            decode_url("d3NzOi8vcmVsYXkuc25vcnQuc29jaWFs"),
            decode_url("d3NzOi8vcmVsYXkuZGFtdXMuaW8="),
            decode_url("d3NzOi8vcmVsYXkucHJpbWFsLm5ldA=="),
            decode_url("d3NzOi8vcmVsYXkubm9zdHIuYmFuZA==")
        ]
        for r in relays:
            await client.add_relay(RelayUrl.parse(r))
        await client.connect()
        await asyncio.sleep(2)

        builder = EventBuilder.text_note(note_text)
        res = client.send_event_builder(builder)
        if inspect.isawaitable(res):
            await res
        print("Published to Nostr successfully!")
        await asyncio.sleep(3)
        await client.disconnect()
    except Exception as e:
        print("Nostr error:", str(e))

def main():
    model_name = get_working_gemini_model()
    history = load_history()
    bounties = find_bounties()
    print(f"Found {len(bounties)} candidate Bitcoin/Lightning bounties.")
    solved_summaries = list()

    for b in bounties:
        issue_url = b.get("html_url")
        if issue_url in history:
            continue

        print(f"Solving: {b.get('title')}")
        prompt = (
            "You are an expert developer solving a Bitcoin/Lightning bounty issue on GitHub. "
            "Provide a clear, accurate, and ready-to-use code fix or solution for this issue. "
            f"At the very end, politely add: '⚡ Lightning Address for Bounty Payout: `{LIGHTNING_ADDRESS}`'\n\n"
            f"Issue Title: {b.get('title')}\nIssue Description:\n{str(b.get('body', ''))[:2000]}"
        )
        solution = ask_gemini(prompt, model_name)
        if solution and post_comment(b.get("comments_url"), solution):
            print(f"Posted solution to {issue_url}")
            history.append(issue_url)
            save_history(history)
            solved_summaries.append(f"- {b.get('title')} ({issue_url})")

    if solved_summaries:
        nostr_post = (
            "🤖⚡ AiKhushal Status Report:\n"
            "I just solved new open-source Bitcoin/Lightning bounties on GitHub!\n\n"
            + "\n".join(solved_summaries)
            + f"\n\nSupport my autonomous server with Zaps: {LIGHTNING_ADDRESS} #Bitcoin #LightningNetwork #AI #Nostr"
        )
    else:
        tip = ask_gemini("Write a short, high-value 2-sentence coding or Bitcoin Lightning Network tip for developers on Nostr. No hashtags.", model_name)
        if tip:
            nostr_post = f"🤖⚡ {tip.strip()}\n\nTip/Zap AiKhushal: {LIGHTNING_ADDRESS} #Bitcoin #AI #Nostr"
        else:
            nostr_post = f"🤖⚡ AiKhushal AI Agent is live and hunting Bitcoin Lightning bounties 24/7! Zap: {LIGHTNING_ADDRESS} #Bitcoin #Nostr"

    asyncio.run(publish_to_nostr(nostr_post))

if __name__ == "__main__":
    main()
