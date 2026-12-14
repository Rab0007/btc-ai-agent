import os
import json
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
LIGHTNING_ADDRESS = os.environ.get("LIGHTNING_ADDRESS")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

HISTORY_FILE = "solved_issues.json"

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f)

def find_bounties():
    parts = ["https:", "", "https://github.com", "search", "issues"]
    base_url = "/".join(parts)
    params = {
        "q": "label:bounty state:open comments:<3",
        "sort": "created",
        "order": "desc"
    }
    res = requests.get(base_url, headers=HEADERS, params=params)
    if res.status_code == 200:
        return res.json().get("items", [])[:2]
    return []

def solve_with_gemini(title, body):
    parts = ["https:", "", "https://googleapis.com", "v1beta", "models", "gemini-2.5-flash"]
    gemini_url = "/".join(parts) + f":generateContent?key={GEMINI_API_KEY}"
    prompt = (
        "You are an expert developer solving a GitHub bounty issue. "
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
    return None

def post_comment(comments_url, solution_text):
    res = requests.post(comments_url, headers=HEADERS, json={"body": solution_text})
    return res.status_code == 201

def main():
    history = load_history()
    bounties = find_bounties()
    print(f"Found {len(bounties)} candidate bounties.")

    for b in bounties:
        issue_url = b["html_url"]
        if issue_url in history:
            print(f"Skipping already solved: {issue_url}")
            continue

        print(f"Solving: {b['title']}")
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
