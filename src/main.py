"""
Private X Intelligence System (FxTwitter v2/v1 + LLM Brief + Multi-Channel Push)
"""
import json
import os
import re
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path
from typing import List

import requests

FX_V2_TIMELINE = "https://api.fxtwitter.com/2/profile/{handle}/statuses?count=15"
FX_V1_STATUS = "https://api.fxtwitter.com/i/status/{tweet_id}"
VX_FALLBACK = "https://api.vxtwitter.com/Twitter/status/{tweet_id}"
HEADERS = {"User-Agent": "ZhishiGuoke-IntelBot/1.0"}

SPAM_PATTERNS = re.compile(
    r"(giveaway|airdrop|whitelist|follow\s*\+\s*rt|comment\s+['\"]|dm\s+me|crypto\s+presale|coupon\s+code)",
    re.IGNORECASE,
)

BJ_TZ = timezone(timedelta(hours=8))


def fetch_json(url: str, timeout: int = 12) -> dict:
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def enrich_tweet(tweet_id: str) -> dict:
    try:
        return fetch_json(FX_V1_STATUS.format(tweet_id=tweet_id)).get("tweet", {})
    except Exception:
        try:
            vx = fetch_json(VX_FALLBACK.format(tweet_id=tweet_id))
            return {
                "text": vx.get("text", ""),
                "likes": vx.get("likes", 0),
                "retweets": vx.get("retweets", 0),
                "views": 0,
                "url": vx.get("tweetURL", ""),
                "author": {"followers": 5000},
            }
        except Exception:
            return {}


def fetch_24h_posts(accounts_cfg: List[dict]) -> List[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    seen_ids = set()
    candidates = []

    for acc in accounts_cfg:
        handle = acc["handle"].lstrip("@")
        weight = float(acc.get("weight", 1.0))
        try:
            data = fetch_json(FX_V2_TIMELINE.format(handle=handle))
            for item in data.get("results", []):
                tid = str(item.get("id", ""))
                if not tid or tid in seen_ids:
                    continue
                created_ts = item.get("created_timestamp")
                if not created_ts or datetime.fromtimestamp(created_ts, tz=timezone.utc) < cutoff:
                    continue

                text = (item.get("text") or "").strip()
                if len(text) < 35 or SPAM_PATTERNS.search(text):
                    continue

                seen_ids.add(tid)
                detail = enrich_tweet(tid)
                likes = detail.get("likes", 0) or 0
                rts = detail.get("retweets", 0) or 0
                views = detail.get("views", 0) or 0
                followers = (detail.get("author") or {}).get("followers", 5000) or 5000

                viral_ratio = (likes + rts * 2) / max(followers, 500)
                score = (likes * 0.4 + rts * 1.2 + views * 0.002) * weight * (1 + min(viral_ratio * 20, 3.0))

                candidates.append({
                    "id": tid,
                    "handle": f"@{handle}",
                    "category": acc["category"],
                    "url": detail.get("url") or f"https://x.com/{handle}/status/{tid}",
                    "text": (detail.get("text") or text)[:1000],
                    "likes": likes,
                    "retweets": rts,
                    "views": views,
                    "is_small_viral": followers < 10000 and viral_ratio > 0.05,
                    "score": round(score, 2),
                })
            time.sleep(0.15)
        except Exception as e:
            print(f"[WARN] @{handle} skipped: {e}")

    deduped, fingerprints = [], set()
    for post in sorted(candidates, key=lambda x: x["score"], reverse=True):
        fp = re.sub(r"\W+", "", post["text"].lower())[:45]
        if fp not in fingerprints:
            fingerprints.add(fp)
            deduped.append(post)
    return deduped[:25]


def generate_brief_with_llm(posts: List[dict], today_str: str) -> str:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.moonshot.cn/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "moonshot-v1-8k").strip()

    if not posts:
        return f"# X 情报早报（{today_str}）\n\n过去 24 小时未抓取到符合条件的高价值推文。"

    if not api_key:
        lines = [f"# X 情报早报（{today_str}）\n", "> 未配置 `LLM_API_KEY`，以下为原始高分推文汇总：\n"]
        for i, p in enumerate(posts[:12], 1):
            tag = "🔥小号爆款 " if p["is_small_viral"] else ""
            lines.append(
                f"### {i}. {tag}[{p['category']}] {p['handle']}\n"
                f"{p['text']}\n- 原文链接：{p['url']}\n"
                f"- 互动：👍 {p['likes']} | 🔁 {p['retweets']} | 👀 {p['views']}\n"
            )
        return "\n".join(lines)

    prompt = f"""你是一名服务于科技自媒体主理人（公众号「知识果壳」）与独立开发者的私人情报分析师。
今天是 {today_str}。以下是过去 24 小时从 100 个优质 X 账号抓取并初筛后的候选推文（JSON）：

{json.dumps(posts, ensure_ascii=False)}

请严格执行以下要求，生成一份 15 分钟内可读完的中文晨间简报（Markdown 格式）：
1. 过滤掉水贴、纯情绪宣泄、软广和重复资讯，精选 8~12 条最高信噪比的情报。
2. 按板块归类：【AI一手资讯】【海外赚钱机会】【潜力开源项目】【免费福利与API】【小号爆款】。
3. 全部翻译并提炼为流畅中文，禁止虚构任何数据或链接。
4. 每条必须包含：
   - **核心内容**（2~3 句直击要点）
   - **原文链接**（必须使用输入 JSON 中的真实 url）
   - **推荐理由**（为什么值得关注）
   - **具体行动建议**（如公众号选题角度、独立开发变现借鉴、工具实操）
"""
    resp = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        },
        timeout=90,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def push_feishu(title: str, content: str):
    webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
    if not webhook:
        return
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": title}, "template": "turquoise"},
            "elements": [{"tag": "markdown", "content": content[:28000]}],
        },
    }
    r = requests.post(webhook, json=payload, timeout=15)
    print(f"[PUSH] Feishu status: {r.status_code}")


def push_serverchan(title: str, content: str):
    key = os.getenv("SERVERCHAN_KEY", "").strip()
    if not key:
        return
    r = requests.post(
        f"https://sctapi.ftqq.com/{key}.send",
        data={"title": title, "desp": content},
        timeout=15,
    )
    print(f"[PUSH] ServerChan status: {r.status_code}")


def push_email(title: str, content: str):
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASS", "").strip()
    to_addr = os.getenv("EMAIL_TO", "").strip()
    if not all([host, user, password, to_addr]):
        return
    port = int(os.getenv("SMTP_PORT", "465"))
    msg = MIMEText(content, "plain", "utf-8")
    msg["Subject"] = title
    msg["From"] = user
    msg["To"] = to_addr
    with smtplib.SMTP_SSL(host, port) as server:
        server.login(user, password)
        server.sendmail(user, [to_addr], msg.as_string())
    print("[PUSH] Email sent successfully.")


def main():
    today_str = datetime.now(BJ_TZ).strftime("%Y-%m-%d")
    accounts_path = Path(__file__).resolve().parent.parent / "accounts.json"
    with open(accounts_path, "r", encoding="utf-8") as f:
        accounts_cfg = json.load(f)

    print(f"[INFO] Fetching 24h posts for {len(accounts_cfg)} accounts...")
    posts = fetch_24h_posts(accounts_cfg)
    print(f"[INFO] Collected {len(posts)} high-signal candidates.")

    brief = generate_brief_with_llm(posts, today_str)

    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(exist_ok=True)
    out_file = reports_dir / f"{today_str}.md"
    out_file.write_text(brief, encoding="utf-8")
    print(f"[INFO] Saved report to {out_file}")

    title = f"X 情报早报 | {today_str}"
    push_feishu(title, brief)
    push_serverchan(title, brief)
    push_email(title, brief)


if __name__ == "__main__":
    main()
