import os
import json
import base64
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
LIGHTNING_ADDRESS = os.environ.get("LIGHTNING_ADDRESS")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")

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
    return []

def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f)

def find_bounties():
    base_url = decode_url("aHR0cHM6Ly9hcGkuZ2l0aHViLmNvbS9zZWFyY2gvaXNzdWVz")
    # अब यह lightning, sats, bitcoin और bounty सभी कीवर्ड्स वाले ओपन इश्यू ढूंढेगा
    queries = [
        "lightning bounty state:open comments:<4",
        "sats bounty state:open comments:<4",
        "bitcoin bounty state:open comments:<4",
        "label:bounty state:open comments:<3"
    ]
    all_items = []
    seen_urls = set()

    for q in queries:
        params = {"q": q, "sort": "created", "order": "desc"}
        res = requests.get(base_url, headers=HEADERS, params=params)
        if res.status_code == 200:
            for item in res.json().get("items", [])[:2]:
                if item["html_url"] not in seen_urls:
                    seen_urls.add(item["html_url"])
                    all_items.append(item)
    return all_items[:3]

def solve_with_gemini(title, body):
    prefix = decode_url("aHR0cHM6Ly9nZW5lcmF0aXZlbGFuZ3VhZ2UuZ29vZ2xlYXBpcy5jb20vdjFiZXRhL21vZGVscy8=")
    gemini_url = f"{prefix}gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    prompt = (
        "You are an expert developer solving a Bitcoin/Lightning bounty issue on GitHub. "
        "Provide a clear, accurate, and ready-to-use code fix or solution for this issue. "
        f"At the very end, politely add: '⚡ Lightning Address for Bounty Payout: `{LIGHTNING_ADDRESS}`'\n\n"
        f"Issue Title: {title}\nIssue Description:\n{str(body)[:2000]}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    res = requests.post(gemini_url, json=payload)
    if res.status_code == 200:
        try:
            return res.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError):
            return None
    print("Gemini API Status:", res.status_code, res.text[:200])
    return None

def post_comment(comments_url, solution_text):
    res = requests.post(comments_url, headers=HEADERS, json={"body": solution_text})
    if res.status_code != 201:
        print("Comment Post Status:", res.status_code, res.text[:200])
    return res.status_code == 201

def main():
    history = load_history()
    bounties = find_bounties()
    print(f"Found {len(bounties)} candidate Bitcoin/Lightning bounties.")

    for b in bounties:
        issue_url = b["html_url"]
        if issue_url in history:
            print(f"Skipping already solved: {issue_url}")
            continue

        print(f"Solving: {b['title']} -> {issue_url}")
        solution = solve_with_gemini(b["title"], b.get("body", ""))
        if solution:
            success = post_comment(b["comments_url"], solution)
            if success:
                print(f"Successfully posted solution to {issue_url}")
                history.append(issue_url)
                save_history(history)
            else:
                print(f"Failed to post comment on {issue_url}")

if __name__ == "__main__":
    main()
