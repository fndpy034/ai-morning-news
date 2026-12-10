(() => {
  "use strict";

  const STORAGE_KEYS = {
    READ: "ai_morning_read_ids_v1",
    SAVED: "ai_morning_saved_articles_v1",
    THEME: "ai_morning_theme_v1",
  };

  // file:// で直接開いたときのプレビュー用フォールバック
  const FALLBACK_SAMPLE = {
    date: "2026-12-10",
    updated_at: "2026-12-10T06:30:00+09:00",
    estimated_minutes: 3,
    is_sample: true,
    morning_brief:
      "これは初期サンプル画面です。GitHub Pages公開後に毎朝6:30ごろ最新AIニュースへ自動更新され、通勤中に3分でサクッと確認できます。",
    articles: [
      {
        id: "sample-01",
        title: "次世代マルチモーダルAIモデルが公開、推論速度とコスト効率が大幅向上",
        category: "最新モデル",
        importance: 3,
        reading_seconds: 35,
        summary_points: [
          "テキスト・画像・音声を統合処理できる最新フラッグシップモデルが発表されました。",
          "従来比で応答速度が約2倍に向上し、API利用コストも大幅に引き下げられています。",
          "無料プランのユーザーにも順次ロールアウトされる予定です。"
        ],
        why_it_matters:
          "日常の調べものや資料作成のレスポンスがさらに高速化され、実用ハードルが一段下がります。",
        source: "OpenAI News",
        url: "https://openai.com/news/",
        published_at: "2026-12-10T05:00:00+09:00"
      },
      {
        id: "sample-02",
        title: "会議議事録からタスク登録まで全自動化する無料AIアシスタントが話題",
        category: "注目ツール",
        importance: 2,
        reading_seconds: 30,
        summary_points: [
          "オンライン会議の音声をリアルタイム文字起こしし、決定事項を自動抽出します。",
          "担当者別のToDoリストを生成し、カレンダーやチャットへ直接連携できます。",
          "日本語の専門用語認識精度も大幅に改善されました。"
        ],
        why_it_matters:
          "議事録作成の手間を数分からゼロに近づけられるため、すぐ仕事に取り入れやすい領域です。",
        source: "TechCrunch AI",
        url: "https://techcrunch.com/category/artificial-intelligence/",
        published_at: "2026-12-10T03:30:00+09:00"
      },
      {
        id: "sample-03",
        title: "国内企業の生成AI導入率が過去最高に、業務定着の鍵は「専用ワークフロー化」",
        category: "ビジネス・動向",
        importance: 2,
        reading_seconds: 30,
        summary_points: [
          "最新調査で国内中堅・大手企業の生成AI活用が実験段階から本格運用へ移行しています。",
          "単発チャット利用だけでなく、社内データ連携や定型業務の自動化が成果を上げています。",
          "一方で社員のリテラシー差を埋める社内ガイドライン整備が課題となっています。"
        ],
        why_it_matters:
          "「AIをどう使うか」から「どの業務に組み込むか」へフェーズが移りつつあります。",
        source: "ITmedia AI+",
        url: "https://www.itmedia.co.jp/aiplus/",
        published_at: "2026-12-09T22:00:00+09:00"
      }
    ]
  };

  const state = {
    currentTab: "today",
    selectedCategory: "すべて",
    latestDigest: null,
    activeDigest: null,
    viewingArchiveDate: null,
    archiveIndex: [],
    readIds: new Set(),
    savedMap: new Map(),
  };

  const els = {
    headerDate: document.getElementById("headerDate"),
    refreshBtn: document.getElementById("refreshBtn"),
    themeBtn: document.getElementById("themeBtn"),
    progressWrap: document.getElementById("progressWrap"),
    progressText: document.getElementById("progressText"),
    readTimeText: document.getElementById("readTimeText"),
    progressTrack: document.getElementById("progressTrack"),
    progressFill: document.getElementById("progressFill"),
    sampleBanner: document.getElementById("sampleBanner"),
    archiveBanner: document.getElementById("archiveBanner"),
    archiveBannerText: document.getElementById("archiveBannerText"),
    backToLatestBtn: document.getElementById("backToLatestBtn"),
    viewToday: document.getElementById("viewToday"),
    viewArchive: document.getElementById("viewArchive"),
    viewSaved: document.getElementById("viewSaved"),
    morningBrief: document.getElementById("morningBrief"),
    updatedAtText: document.getElementById("updatedAtText"),
    completeBanner: document.getElementById("completeBanner"),
    categoryBar: document.getElementById("categoryBar"),
    articlesList: document.getElementById("articlesList"),
    archiveList: document.getElementById("archiveList"),
    savedList: document.getElementById("savedList"),
    savedCountBadge: document.getElementById("savedCountBadge"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;

  function showToast(message) {
    els.toast.textContent = message;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      els.toast.classList.remove("show");
    }, 2000);
  }

  function loadStorage() {
    try {
      const readRaw = JSON.parse(localStorage.getItem(STORAGE_KEYS.READ) || "[]");
      state.readIds = new Set(Array.isArray(readRaw) ? readRaw : []);
    } catch {
      state.readIds = new Set();
    }

    try {
      const savedRaw = JSON.parse(localStorage.getItem(STORAGE_KEYS.SAVED) || "[]");
      state.savedMap = new Map();
      if (Array.isArray(savedRaw)) {
        for (const item of savedRaw) {
          if (item && item.id) state.savedMap.set(item.id, item);
        }
      }
    } catch {
      state.savedMap = new Map();
    }

    const savedTheme = localStorage.getItem(STORAGE_KEYS.THEME);
    if (savedTheme === "dark" || savedTheme === "light") {
      document.documentElement.setAttribute("data-theme", savedTheme);
    }
  }

  function persistRead() {
    const trimmed = Array.from(state.readIds).slice(-300);
    localStorage.setItem(STORAGE_KEYS.READ, JSON.stringify(trimmed));
  }

  function persistSaved() {
    const arr = Array.from(state.savedMap.values());
    localStorage.setItem(STORAGE_KEYS.SAVED, JSON.stringify(arr));
    updateSavedBadge();
  }

  function updateSavedBadge() {
    const count = state.savedMap.size;
    els.savedCountBadge.textContent = String(count);
    els.savedCountBadge.classList.toggle("hidden", count === 0);
  }

  function formatJpDate(dateStr) {
    if (!dateStr) return "";
    const parts = dateStr.split("-").map(Number);
    if (parts.length !== 3) return dateStr;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    const days = ["日", "月", "火", "水", "木", "金", "土"];
    return `${parts[0]}年${parts[1]}月${parts[2]}日（${days[d.getDay()]}）`;
  }

  function formatUpdatedTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `最終更新 ${hh}:${mm}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    try {
      const parsed = new URL(url);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      // ignore invalid URL
    }
    return "#";
  }

  async function fetchJson(path, bustCache = false) {
    const url = bustCache ? `${path}?t=${Date.now()}` : path;
    const res = await fetch(url, { cache: bustCache ? "no-store" : "default" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async function loadInitialData(bustCache = false) {
    try {
      const [latest, index] = await Promise.all([
        fetchJson("./data/latest.json", bustCache),
        fetchJson("./data/index.json", bustCache).catch(() => ({ dates: [] })),
      ]);
      state.latestDigest = latest;
      state.archiveIndex = Array.isArray(index.dates) ? index.dates : [];
    } catch (err) {
      console.warn("JSONの読み込みに失敗したためサンプルデータを使用します:", err);
      state.latestDigest = FALLBACK_SAMPLE;
      state.archiveIndex = [
        {
          date: FALLBACK_SAMPLE.date,
          count: FALLBACK_SAMPLE.articles.length,
          estimated_minutes: FALLBACK_SAMPLE.estimated_minutes,
          morning_brief: FALLBACK_SAMPLE.morning_brief,
          is_sample: true,
        },
      ];
    }

    if (!state.viewingArchiveDate) {
      state.activeDigest = state.latestDigest;
    }
    renderAll();
  }

  async function openArchiveEdition(dateStr) {
    if (state.latestDigest && state.latestDigest.date === dateStr) {
      state.viewingArchiveDate = null;
      state.activeDigest = state.latestDigest;
      state.selectedCategory = "すべて";
      switchTab("today");
      renderAll();
      return;
    }

    try {
      const data = await fetchJson(`./data/archive/${encodeURIComponent(dateStr)}.json`);
      state.viewingArchiveDate = dateStr;
      state.activeDigest = data;
      state.selectedCategory = "すべて";
      switchTab("today");
      renderAll();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch {
      showToast("過去号の読み込みに失敗しました");
    }
  }

  function renderArticleCard(article, { isSavedView = false } = {}) {
    const isRead = state.readIds.has(article.id);
    const isSaved = state.savedMap.has(article.id);
    const pointsHtml = (article.summary_points || [])
      .map((p) => `<li>${escapeHtml(p)}</li>`)
      .join("");

    const topBadge =
      article.importance >= 3
        ? `<span class="badge badge-top">必読</span>`
        : "";

    const readBtnHtml = isSavedView
      ? ""
      : `<button type="button" class="action-btn ${isRead ? "active-read" : ""}" data-action="read" data-id="${escapeHtml(article.id)}">
           <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
           <span>${isRead ? "既読" : "読了"}</span>
         </button>`;

    const whyHtml = article.why_it_matters
      ? `<div class="why-box"><span class="why-label">押さえどころ</span>${escapeHtml(article.why_it_matters)}</div>`
      : "";

    return `
      <article class="article-card ${!isSavedView && isRead ? "is-read" : ""}" data-article-id="${escapeHtml(article.id)}">
        <div class="card-meta">
          ${topBadge}
          <span class="badge badge-cat">${escapeHtml(article.category)}</span>
          <span class="badge-source">${escapeHtml(article.source)}</span>
          <span class="badge-time">約${Number(article.reading_seconds) || 30}秒</span>
        </div>
        <h3 class="card-title">${escapeHtml(article.title)}</h3>
        <ul class="summary-list">${pointsHtml}</ul>
        ${whyHtml}
        <div class="card-actions">
          ${readBtnHtml}
          <button type="button" class="action-btn ${isSaved ? "active-save" : ""}" data-action="save" data-id="${escapeHtml(article.id)}">
            <svg viewBox="0 0 24 24" fill="${isSaved ? "currentColor" : "none"}" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/></svg>
            <span>${isSaved ? "保存済" : "保存"}</span>
          </button>
          <button type="button" class="action-btn" data-action="share" data-id="${escapeHtml(article.id)}" aria-label="共有">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg>
          </button>
          <a class="action-btn action-btn-open" href="${safeUrl(article.url)}" target="_blank" rel="noopener noreferrer" data-action="open" data-id="${escapeHtml(article.id)}">
            <span>元記事</span>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
          </a>
        </div>
      </article>
    `;
  }

  function renderTodayView() {
    const digest = state.activeDigest;
    if (!digest) return;

    els.headerDate.textContent = formatJpDate(digest.date);
    els.morningBrief.textContent = digest.morning_brief || "";
    els.updatedAtText.textContent = formatUpdatedTime(digest.updated_at);
    els.readTimeText.textContent = `約${digest.estimated_minutes || 3}分で読了`;

    els.sampleBanner.classList.toggle("hidden", !digest.is_sample);

    const isArchive = Boolean(state.viewingArchiveDate);
    els.archiveBanner.classList.toggle("hidden", !isArchive);
    if (isArchive) {
      els.archiveBannerText.textContent = `${formatJpDate(digest.date)} のバックナンバーを表示中`;
    }

    const allArticles = digest.articles || [];
    const readCount = allArticles.filter((a) => state.readIds.has(a.id)).length;
    const totalCount = allArticles.length;
    const pct = totalCount > 0 ? Math.round((readCount / totalCount) * 100) : 0;

    els.progressText.textContent = `${readCount} / ${totalCount} 読了`;
    els.progressFill.style.width = `${pct}%`;
    els.progressTrack.setAttribute("aria-valuenow", String(pct));
    els.completeBanner.classList.toggle("hidden", !(totalCount > 0 && readCount === totalCount));

    // カテゴリチップ状態同期
    els.categoryBar.querySelectorAll(".cat-chip").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.category === state.selectedCategory);
    });

    const filtered =
      state.selectedCategory === "すべて"
        ? allArticles
        : allArticles.filter((a) => a.category === state.selectedCategory);

    if (filtered.length === 0) {
      els.articlesList.innerHTML = `<div class="empty-state">このカテゴリの記事は本日ありません。</div>`;
    } else {
      els.articlesList.innerHTML = filtered
        .map((article) => renderArticleCard(article))
        .join("");
    }
  }

  function renderArchiveView() {
    if (!state.archiveIndex.length) {
      els.archiveList.innerHTML = `<div class="empty-state">バックナンバーはまだありません。</div>`;
      return;
    }

    els.archiveList.innerHTML = state.archiveIndex
      .map(
        (item) => `
          <button type="button" class="archive-item" data-date="${escapeHtml(item.date)}">
            <div class="archive-item-head">
              <span class="archive-date">${escapeHtml(formatJpDate(item.date))}${item.is_sample ? "（サンプル）" : ""}</span>
              <span class="archive-count">${Number(item.count) || 0}件 / 約${Number(item.estimated_minutes) || 3}分</span>
            </div>
            <p class="archive-brief">${escapeHtml(item.morning_brief || "")}</p>
          </button>
        `
      )
      .join("");
  }

  function renderSavedView() {
    const saved = Array.from(state.savedMap.values()).reverse();
    if (!saved.length) {
      els.savedList.innerHTML = `<div class="empty-state">保存した記事はまだありません。<br>気になるニュースの「保存」をタップしてストックできます。</div>`;
      return;
    }
    els.savedList.innerHTML = saved
      .map((article) => renderArticleCard(article, { isSavedView: true }))
      .join("");
  }

  function renderAll() {
    updateSavedBadge();
    renderTodayView();
    renderArchiveView();
    renderSavedView();
  }

  function switchTab(tab) {
    state.currentTab = tab;
    els.viewToday.classList.toggle("hidden", tab !== "today");
    els.viewArchive.classList.toggle("hidden", tab !== "archive");
    els.viewSaved.classList.toggle("hidden", tab !== "saved");
    els.progressWrap.classList.toggle("hidden", tab !== "today");

    document.querySelectorAll(".tab-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tab);
    });
  }

  function findArticleById(id) {
    if (state.activeDigest && Array.isArray(state.activeDigest.articles)) {
      const found = state.activeDigest.articles.find((a) => a.id === id);
      if (found) return found;
    }
    if (state.savedMap.has(id)) return state.savedMap.get(id);
    return null;
  }

  async function handleCardClick(e) {
    const btn = e.target.closest("[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = btn.dataset.id;
    const article = findArticleById(id);
    if (!article) return;

    if (action === "read") {
      if (state.readIds.has(id)) {
        state.readIds.delete(id);
      } else {
        state.readIds.add(id);
      }
      persistRead();
      renderTodayView();
    } else if (action === "save") {
      if (state.savedMap.has(id)) {
        state.savedMap.delete(id);
        showToast("保存リストから削除しました");
      } else {
        state.savedMap.set(id, article);
        showToast("あとで読むに保存しました");
      }
      persistSaved();
      renderTodayView();
      renderSavedView();
    } else if (action === "open") {
      // 元記事を開いたら自動で既読にする
      if (!state.readIds.has(id)) {
        state.readIds.add(id);
        persistRead();
        renderTodayView();
      }
    } else if (action === "share") {
      const text = `${article.title}\n${article.url}`;
      if (navigator.share) {
        try {
          await navigator.share({ title: article.title, url: article.url });
        } catch {
          // ユーザーキャンセルは無視
        }
      } else if (navigator.clipboard) {
        try {
          await navigator.clipboard.writeText(text);
          showToast("リンクをコピーしました");
        } catch {
          showToast("コピーできませんでした");
        }
      }
    }
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme");
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDarkNow = current ? current === "dark" : prefersDark;
    const next = isDarkNow ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(STORAGE_KEYS.THEME, next);
    showToast(next === "dark" ? "ダークモードに切り替えました" : "ライトモードに切り替えました");
  }

  function registerServiceWorker() {
    if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
  }

  function bindEvents() {
    els.categoryBar.addEventListener("click", (e) => {
      const chip = e.target.closest(".cat-chip");
      if (!chip) return;
      state.selectedCategory = chip.dataset.category;
      renderTodayView();
    });

    els.articlesList.addEventListener("click", handleCardClick);
    els.savedList.addEventListener("click", handleCardClick);

    els.archiveList.addEventListener("click", (e) => {
      const item = e.target.closest(".archive-item");
      if (!item) return;
      openArchiveEdition(item.dataset.date);
    });

    els.backToLatestBtn.addEventListener("click", () => {
      state.viewingArchiveDate = null;
      state.activeDigest = state.latestDigest;
      state.selectedCategory = "すべて";
      renderTodayView();
    });

    document.querySelectorAll(".tab-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchTab(btn.dataset.tab);
        window.scrollTo({ top: 0, behavior: "instant" });
      });
    });

    els.refreshBtn.addEventListener("click", async () => {
      els.refreshBtn.classList.add("spinning");
      state.viewingArchiveDate = null;
      await loadInitialData(true);
      setTimeout(() => els.refreshBtn.classList.remove("spinning"), 400);
      showToast("最新データをチェックしました");
    });

    els.themeBtn.addEventListener("click", toggleTheme);
  }

  loadStorage();
  bindEvents();
  registerServiceWorker();
  loadInitialData(false);
})();
