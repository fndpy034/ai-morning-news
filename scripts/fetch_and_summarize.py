#!/usr/bin/env python3
"""
毎朝のAIニュースをRSSから収集し、Gemini API（無料枠）で
スマホ向けの3行要約JSONを生成するスクリプト。
外部パッケージ不要（Python 3.11+ 標準ライブラリのみ）。
"""

from __future__ import annotations

import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

JST = timezone(timedelta(hours=9))
ROOT_DIR = Path(__file__).resolve().parent.parent
FEEDS_FILE = ROOT_DIR / "scripts" / "feeds.json"
DATA_DIR = ROOT_DIR / "docs" / "data"
ARCHIVE_DIR = DATA_DIR / "archive"
LATEST_FILE = DATA_DIR / "latest.json"
INDEX_FILE = DATA_DIR / "index.json"

MAX_ITEMS_PER_FEED = 8
MAX_CANDIDATES_FOR_LLM = 36
LOOKBACK_HOURS = 54
MAX_ARCHIVE_DAYS = 30
TARGET_ARTICLE_COUNT = 6

PRIORITY_MODELS = [
    "gemini-flash-latest",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash-preview",
]

GROQ_PRIORITY_MODELS = [
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "openai/gpt-oss-120b",
    "qwen/qwen3-32b",
    "llama-3.1-8b-instant",
]

VALID_CATEGORIES = {
    "最新モデル",
    "注目ツール",
    "ビジネス・動向",
    "開発・技術",
}

USER_AGENT = (
    "Mozilla/5.0 (compatible; AINewsMorningBot/1.0; "
    "+https://github.com/actions)"
)


def log(msg: str) -> None:
    print(msg, flush=True)


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None

    # RFC 2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(JST)
    except Exception:
        pass

    # ISO 8601 (Atom updated/published)
    iso = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(JST)
    except Exception:
        return None


def fetch_url(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def extract_child_text(elem: ET.Element, names: tuple[str, ...]) -> str:
    for child in elem:
        if local_name(child.tag) in names:
            if child.text and child.text.strip():
                return child.text.strip()
    return ""


def extract_atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if local_name(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "alternate").strip().lower()
            if href:
                if rel == "alternate":
                    return href
                if not fallback:
                    fallback = href
            elif child.text and child.text.strip():
                fallback = child.text.strip()
    return fallback


def parse_feed(xml_bytes: bytes, feed_meta: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    root = ET.fromstring(xml_bytes)
    root_name = local_name(root.tag)

    if root_name == "feed":
        # Atom feed
        for entry in root:
            if local_name(entry.tag) != "entry":
                continue
            title = clean_html(extract_child_text(entry, ("title",)))
            link = extract_atom_link(entry)
            summary = clean_html(
                extract_child_text(entry, ("summary", "content", "description"))
            )
            pub_raw = extract_child_text(entry, ("published", "updated"))
            pub_dt = parse_datetime(pub_raw)
            if title and link:
                items.append(
                    {
                        "title": title,
                        "url": link,
                        "snippet": summary[:400],
                        "source": feed_meta["name"],
                        "lang": feed_meta.get("lang", "en"),
                        "category_hint": feed_meta.get("category_hint", "ビジネス・動向"),
                        "published_dt": pub_dt,
                    }
                )
    else:
        # RSS 2.0 / RDF
        for elem in root.iter():
            if local_name(elem.tag) != "item":
                continue
            title = clean_html(extract_child_text(elem, ("title",)))
            link = extract_child_text(elem, ("link",))
            summary = clean_html(
                extract_child_text(elem, ("description", "encoded", "summary"))
            )
            pub_raw = extract_child_text(elem, ("pubdate", "date", "published", "updated"))
            pub_dt = parse_datetime(pub_raw)
            if title and link:
                items.append(
                    {
                        "title": title,
                        "url": link,
                        "snippet": summary[:400],
                        "source": feed_meta["name"],
                        "lang": feed_meta.get("lang", "ja"),
                        "category_hint": feed_meta.get("category_hint", "ビジネス・動向"),
                        "published_dt": pub_dt,
                    }
                )

    return items[:MAX_ITEMS_PER_FEED]


def load_recent_covered_urls(today_str: str, days: int = 3) -> set[str]:
    urls: set[str] = set()
    if not ARCHIVE_DIR.exists():
        return urls

    files = sorted(ARCHIVE_DIR.glob("*.json"), reverse=True)
    checked = 0
    for f in files:
        if f.stem == today_str:
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("is_sample"):
                continue
            for art in data.get("articles", []):
                if art.get("url"):
                    urls.add(art["url"])
            checked += 1
            if checked >= days:
                break
        except Exception:
            continue
    return urls


def collect_candidates(now_jst: datetime, excluded_urls: set[str]) -> list[dict[str, Any]]:
    feeds_config = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    cutoff = now_jst - timedelta(hours=LOOKBACK_HOURS)

    recent_items: list[dict[str, Any]] = []
    fallback_items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()

    for feed in feeds_config.get("feeds", []):
        name = feed["name"]
        url = feed["url"]
        try:
            raw = fetch_url(url)
            parsed = parse_feed(raw, feed)
            log(f"[OK] {name}: {len(parsed)}件取得")
        except Exception as exc:
            log(f"[WARN] {name} の取得に失敗しました: {exc}")
            continue

        for item in parsed:
            norm_url = item["url"].split("?utm_")[0].strip()
            norm_title = re.sub(r"\W+", "", item["title"].lower())[:50]
            if not norm_url or norm_url in seen_urls or norm_url in excluded_urls:
                continue
            if norm_title and norm_title in seen_titles:
                continue

            seen_urls.add(norm_url)
            if norm_title:
                seen_titles.add(norm_title)

            pub_dt: datetime | None = item["published_dt"]
            record = {
                "title": item["title"],
                "url": item["url"],
                "snippet": item["snippet"],
                "source": item["source"],
                "lang": item["lang"],
                "category_hint": item["category_hint"],
                "published_at": pub_dt.isoformat() if pub_dt else now_jst.isoformat(),
                "_sort_ts": pub_dt.timestamp() if pub_dt else 0.0,
            }

            if pub_dt is None or pub_dt >= cutoff:
                recent_items.append(record)
            else:
                fallback_items.append(record)

    recent_items.sort(key=lambda x: x["_sort_ts"], reverse=True)
    fallback_items.sort(key=lambda x: x["_sort_ts"], reverse=True)

    combined = recent_items[:MAX_CANDIDATES_FOR_LLM]
    if len(combined) < 12:
        combined.extend(fallback_items[: max(0, 18 - len(combined))])

    for item in combined:
        item.pop("_sort_ts", None)

    return combined


def build_prompt(candidates: list[dict[str, Any]], today_str: str) -> str:
    numbered = []
    for idx, c in enumerate(candidates, start=1):
        numbered.append(
            {
                "id": idx,
                "source": c["source"],
                "lang": c["lang"],
                "category_hint": c["category_hint"],
                "published_at": c["published_at"],
                "title": c["title"],
                "snippet": c["snippet"],
                "url": c["url"],
            }
        )

    candidates_json = json.dumps(numbered, ensure_ascii=False, indent=2)

    return f"""あなたは多忙なビジネスパーソンやAI関心層向けの「AI朝刊」編集長です。
本日は {today_str} です。以下の最新ニュース候補リストから、通勤時間にスマホで「3分でサクッと」読めるように、重要で注目度の高い記事を厳選して日本語で要約してください。

## 選定・編集ルール
1. **記事数**: 必ず **5〜7件**（理想は {TARGET_ARTICLE_COUNT} 件）を厳選する。
2. **バランス重視**: 「最新モデル」「注目ツール」「ビジネス・動向」「開発・技術」が偏りすぎないようバランスよく選ぶ。国内・海外の重要な話題を混ぜる。
3. **重複排除**: 同じニュースを扱う複数ソースの候補は1件にまとめる。
4. **正確性**: 候補のタイトル・概要に書かれていない数値や事実を捏造しない。英語記事は自然な日本語に翻訳・要約する。
5. **スマホ最適化**:
   - `title`: 30〜42文字程度のわかりやすい日本語見出し
   - `summary_points`: 必ず **3行（要素数3の配列）**。各行35〜55文字程度で、丁寧なです・ます調で読みやすく
   - `why_it_matters`: 「押さえどころ」として、なぜ重要か・生活や仕事にどう関わるかを1〜2文（60〜95文字程度）で解説
   - `morning_brief`: 今日のAI界隈の全体感をひとことで掴める導入コメント（2文、70〜110文字程度）
6. **URLと公開日時**: 必ず候補リスト内の `url` と `published_at` をそのまま正確に引き継ぐ。

## 出力JSONスキーマ（JSONのみ出力）
{{
  "morning_brief": "今朝のAIニュース全体の2文まとめ",
  "articles": [
    {{
      "title": "日本語の見出し",
      "category": "最新モデル | 注目ツール | ビジネス・動向 | 開発・技術",
      "importance": 3,
      "reading_seconds": 30,
      "summary_points": [
        "1行目の要点",
        "2行目の要点",
        "3行目の要点"
      ],
      "why_it_matters": "押さえどころ・ひとこと解説",
      "source": "媒体名（例: OpenAI, TechCrunch, ITmedia AI+）",
      "url": "候補の元記事URL",
      "published_at": "候補のpublished_at"
    }}
  ]
}}

※ `importance` は 3（今日のトップ・必読）、2（注目）、1（チェック）の整数にしてください。最重要記事は先頭に配置してください。

## ニュース候補リスト
{candidates_json}
"""


def _extract_version(model_name: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", model_name.lower())
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return 0.0


def discover_available_models(api_key: str) -> list[str]:
    """現在このAPIキーで利用可能な generateContent 対応モデル一覧を全ページ自動取得する"""
    all_models: list[dict[str, Any]] = []
    next_token = ""

    for _ in range(5):
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
        if next_token:
            url += f"&pageToken={urllib.parse.quote(next_token)}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "x-goog-api-key": api_key,
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            all_models.extend(data.get("models", []))
            next_token = str(data.get("nextPageToken") or "").strip()
            if not next_token:
                break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
            log(f"[WARN] モデル一覧の自動取得に失敗 HTTP {exc.code}: {err_body}")
            break
        except Exception as exc:
            log(f"[WARN] モデル一覧の自動取得に失敗: {exc}")
            break

    skip_tokens = (
        "tts",
        "image",
        "audio",
        "embedding",
        "robotics",
        "computer-use",
        "deep-research",
        "thinking",
        "vision",
        "transcribe",
        "exp-",
    )
    supported: list[str] = []
    for m in all_models:
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = str(m.get("name") or "")
        if name.startswith("models/"):
            name = name[len("models/") :]
        lower = name.lower()
        if not lower.startswith("gemini-"):
            continue
        if any(tok in lower for tok in skip_tokens):
            continue
        supported.append(name)

    def priority(name: str) -> tuple[float, int, str]:
        lower = name.lower()
        ver = _extract_version(lower)
        # 新しいバージョン（例: 3.5 > 3.0 > 2.5）を最優先、同バージョン内では flash > flash-lite > pro
        if lower == "gemini-flash-latest":
            return (-99.0, 0, lower)
        tier = 5
        if "flash" in lower and "lite" not in lower and "preview" not in lower:
            tier = 1
        elif "flash-lite" in lower and "preview" not in lower:
            tier = 2
        elif "flash" in lower:
            tier = 3
        elif "pro" in lower and "preview" not in lower:
            tier = 4
        return (-ver, tier, lower)

    supported.sort(key=priority)
    log(f"[INFO] 利用可能なGeminiモデル(最新優先・上位10件): {supported[:10]}")
    return supported


def call_gemini_api(prompt: str, api_key: str) -> dict[str, Any]:
    env_model = os.environ.get("GEMINI_MODEL", "").strip()
    discovered = discover_available_models(api_key)

    models: list[str] = []
    for m in ([env_model] if env_model else []) + PRIORITY_MODELS + discovered[:12]:
        if m and m not in models:
            models.append(m)

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "responseMimeType": "application/json",
        },
    }
    body = json.dumps(payload).encode("utf-8")

    last_error: Exception | None = None
    retry_delays = [0, 8]
    candidate_models = list(models)

    for round_num, delay in enumerate(retry_delays, start=1):
        if delay > 0:
            log(f"[INFO] 混雑(503)のため {delay} 秒待機してから再試行します (第{round_num}ラウンド)...")
            time.sleep(delay)

        next_round_models: list[str] = []
        idx = 0
        while idx < len(candidate_models):
            model = candidate_models[idx]
            idx += 1
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                method="POST",
            )
            try:
                log(f"[INFO] Gemini API 呼び出し中: {model}")
                with urllib.request.urlopen(req, timeout=90) as resp:
                    result = json.loads(resp.read().decode("utf-8"))

                candidates = result.get("candidates") or []
                if not candidates:
                    raise ValueError(f"candidatesが空です: {result}")

                parts = candidates[0].get("content", {}).get("parts", [])
                raw_text = "".join(p.get("text", "") for p in parts).strip()
                if not raw_text:
                    raise ValueError("レスポンステキストが空です")

                raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                raw_text = re.sub(r"\s*```$", "", raw_text)

                parsed = json.loads(raw_text)
                log(f"[OK] Gemini API 成功 ({model})")
                return parsed
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
                log(f"[WARN] モデル {model} でHTTPエラー {exc.code}: {err_body}")
                if exc.code in (500, 502, 503, 504):
                    if model not in next_round_models:
                        next_round_models.append(model)
                elif exc.code == 429 and "limit: 0" not in err_body:
                    if model not in next_round_models:
                        next_round_models.append(model)
                # エラー文に推奨モデル（例: models/gemini-3.5-flash-lite）が書かれていれば自動追加
                for suggested in re.findall(r"models/(gemini-[a-z0-9.-]+)", err_body):
                    suggested = suggested.rstrip(".")
                    if suggested and suggested not in candidate_models:
                        candidate_models.insert(idx, suggested)
                last_error = exc
            except Exception as exc:
                log(f"[WARN] モデル {model} でエラー: {exc}")
                last_error = exc

        if not next_round_models:
            break
        candidate_models = next_round_models[:6]

    raise RuntimeError(f"すべてのGeminiモデル呼び出しに失敗しました: {last_error}")


def discover_groq_models(api_key: str) -> list[str]:
    """現在利用可能な Groq のチャットモデル一覧を自動取得する"""
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/models",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        log(f"[WARN] Groqモデル一覧の自動取得に失敗: {exc}")
        return []

    skip_tokens = (
        "whisper",
        "tts",
        "guard",
        "orpheus",
        "playai",
        "distil",
        "allam",
        "compound",
    )
    found: list[str] = []
    for item in data.get("data", []):
        model_id = str(item.get("id") or "").strip()
        lower = model_id.lower()
        if not model_id or any(tok in lower for tok in skip_tokens):
            continue
        found.append(model_id)

    log(f"[INFO] 利用可能なGroqモデル(上位10件): {found[:10]}")
    return found


def call_groq_api(prompt: str, api_key: str) -> dict[str, Any]:
    env_model = os.environ.get("GROQ_MODEL", "").strip()
    discovered = discover_groq_models(api_key)

    models: list[str] = []
    for m in ([env_model] if env_model else []) + GROQ_PRIORITY_MODELS + discovered:
        if m and m not in models:
            models.append(m)

    last_error: Exception | None = None
    for model in models[:8]:
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "あなたは日本語のAIニュース編集長です。指示されたスキーマに従い、有効なJSONオブジェクトのみを出力してください。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
        }
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        try:
            log(f"[INFO] Groq API 呼び出し中: {model}")
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            choices = result.get("choices") or []
            if not choices:
                raise ValueError(f"choicesが空です: {result}")

            raw_text = str(choices[0].get("message", {}).get("content") or "").strip()
            if not raw_text:
                raise ValueError("レスポンステキストが空です")

            raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

            parsed = json.loads(raw_text)
            log(f"[OK] Groq API 成功 ({model})")
            return parsed
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
            log(f"[WARN] Groqモデル {model} でHTTPエラー {exc.code}: {err_body}")
            last_error = exc
        except Exception as exc:
            log(f"[WARN] Groqモデル {model} でエラー: {exc}")
            last_error = exc

    raise RuntimeError(f"すべてのGroqモデル呼び出しに失敗しました: {last_error}")


def generate_summary_with_fallback(
    prompt: str, gemini_key: str, groq_key: str
) -> dict[str, Any]:
    errors: list[str] = []

    if gemini_key:
        try:
            return call_gemini_api(prompt, gemini_key)
        except Exception as exc:
            log(f"[WARN] Gemini API 失敗のためフォールバックを確認します: {exc}")
            errors.append(f"Gemini: {exc}")

    if groq_key:
        log("[INFO] 予備AI（Groq API）へ自動切替します")
        try:
            return call_groq_api(prompt, groq_key)
        except Exception as exc:
            log(f"[WARN] Groq API でも失敗しました: {exc}")
            errors.append(f"Groq: {exc}")

    raise RuntimeError(" / ".join(errors) or "利用可能なAI APIキーがありません")


def sanitize_digest(
    llm_data: dict[str, Any],
    candidates: list[dict[str, Any]],
    now_jst: datetime,
) -> dict[str, Any]:
    valid_urls = {c["url"]: c for c in candidates}
    raw_articles = llm_data.get("articles") or []
    cleaned_articles: list[dict[str, Any]] = []

    for idx, art in enumerate(raw_articles[:8], start=1):
        url = str(art.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue

        matched = valid_urls.get(url)
        category = str(art.get("category") or "ビジネス・動向").strip()
        if category not in VALID_CATEGORIES:
            category = matched["category_hint"] if matched else "ビジネス・動向"

        points = [
            str(p).strip()
            for p in (art.get("summary_points") or [])
            if str(p).strip()
        ][:3]
        if not points:
            continue

        try:
            importance = int(art.get("importance", 2))
        except (TypeError, ValueError):
            importance = 2
        importance = max(1, min(3, importance))

        try:
            reading_seconds = int(art.get("reading_seconds", 30))
        except (TypeError, ValueError):
            reading_seconds = 30
        reading_seconds = max(15, min(90, reading_seconds))

        source = str(art.get("source") or (matched["source"] if matched else "AI News")).strip()
        published_at = str(
            art.get("published_at")
            or (matched["published_at"] if matched else now_jst.isoformat())
        ).strip()

        cleaned_articles.append(
            {
                "id": f"{now_jst.strftime('%Y%m%d')}-{idx:02d}",
                "title": str(art.get("title") or "").strip()[:80],
                "category": category,
                "importance": importance,
                "reading_seconds": reading_seconds,
                "summary_points": points,
                "why_it_matters": str(art.get("why_it_matters") or "").strip()[:200],
                "source": source[:40],
                "url": url,
                "published_at": published_at,
            }
        )

    if not cleaned_articles:
        raise RuntimeError("有効な要約記事が1件も生成されませんでした。")

    total_seconds = sum(a["reading_seconds"] for a in cleaned_articles)
    est_minutes = max(1, round(total_seconds / 60))

    morning_brief = str(llm_data.get("morning_brief") or "").strip()
    if not morning_brief:
        morning_brief = "今朝の注目AIニュースを厳選してお届けします。通勤時間に3分でチェックしましょう。"

    return {
        "date": now_jst.strftime("%Y-%m-%d"),
        "updated_at": now_jst.isoformat(),
        "estimated_minutes": est_minutes,
        "morning_brief": morning_brief,
        "is_sample": False,
        "articles": cleaned_articles,
    }


def save_outputs(digest: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    date_str = digest["date"]
    archive_file = ARCHIVE_DIR / f"{date_str}.json"

    serialized = json.dumps(digest, ensure_ascii=False, indent=2) + "\n"
    LATEST_FILE.write_text(serialized, encoding="utf-8")
    archive_file.write_text(serialized, encoding="utf-8")

    # 古いアーカイブを削除してリポジトリ肥大化を防止
    archive_files = sorted(ARCHIVE_DIR.glob("*.json"), reverse=True)
    for old_file in archive_files[MAX_ARCHIVE_DAYS:]:
        old_file.unlink(missing_ok=True)

    # バックナンバー用インデックスを再生成
    entries: list[dict[str, Any]] = []
    for f in sorted(ARCHIVE_DIR.glob("*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            entries.append(
                {
                    "date": d.get("date", f.stem),
                    "count": len(d.get("articles", [])),
                    "estimated_minutes": d.get("estimated_minutes", 3),
                    "morning_brief": d.get("morning_brief", ""),
                    "is_sample": bool(d.get("is_sample", False)),
                }
            )
        except Exception:
            continue

    index_payload = {
        "updated_at": digest["updated_at"],
        "dates": entries,
    }
    INDEX_FILE.write_text(
        json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    log(f"[OK] 保存完了: {LATEST_FILE} / {archive_file}（記事数: {len(digest['articles'])}件）")


def main() -> int:
    gemini_key = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
    groq_key = re.sub(r"\s+", "", os.environ.get("GROQ_API_KEY", ""))
    if not gemini_key and not groq_key:
        log(
            "[ERROR] GEMINI_API_KEY または GROQ_API_KEY が設定されていません。"
            "GitHub の Settings > Secrets and variables > Actions に登録してください。"
        )
        return 1

    now_jst = datetime.now(JST)
    today_str = now_jst.strftime("%Y-%m-%d")
    log(f"[INFO] AI朝刊 生成開始: {today_str} ({now_jst.strftime('%H:%M JST')})")

    excluded_urls = load_recent_covered_urls(today_str, days=3)
    candidates = collect_candidates(now_jst, excluded_urls)
    if not candidates:
        log("[ERROR] RSSから記事候補を取得できませんでした。")
        return 1

    log(f"[INFO] 候補記事 {len(candidates)} 件をAI要約へ送信します")
    prompt = build_prompt(candidates, today_str)
    llm_data = generate_summary_with_fallback(prompt, gemini_key, groq_key)
    digest = sanitize_digest(llm_data, candidates, now_jst)
    save_outputs(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
