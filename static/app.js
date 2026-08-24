"use strict";

/* ===========================================================
 * Bedrockモデル当てクイズ - フロントエンドロジック
 * ===========================================================
 * モックモード:
 *  開発中の疎通確認用。USE_MOCK=true にすると fetch を使わず
 *  下記モックJSONを返す。最終コミットでは必ず false にすること。
 * =========================================================== */
const USE_MOCK = false;

const MOCK_GENRES_RESPONSE = {
  genres: [
    {
      key: "coding",
      label: "コーディング",
      description: "プログラミングに関するお題です",
      prompt_templates: [
        "FizzBuzzを普通じゃない一風変わった方法で実装してください。言語は自由です。",
        "再帰を使わずにフィボナッチ数列のn番目を計算する関数を書き、その設計判断について一言コメントしてください。",
      ],
    },
    {
      key: "cooking",
      label: "料理",
      description: "レシピや調理法に関するお題です",
      prompt_templates: ["卵を使った簡単な朝食レシピを1つ教えてください。"],
    },
    {
      key: "trivia",
      label: "雑学",
      description: "世の中の面白い雑学に関するお題です",
      prompt_templates: ["意外と知られていない雑学を1つ教えてください。"],
    },
  ],
};

const MOCK_START_RESPONSE = {
  session_id: "mock-session-0001",
  genre: "coding",
  prompt_text: "Pythonでリストの重複を除去する最も簡潔な方法を教えてください。",
  answers: [
    {
      anon_label: "A",
      text: "list(set(your_list)) を使うのが最も簡潔です。ただし順序は保持されません。",
      input_tokens: 32,
      output_tokens: 48,
      estimated_cost_usd: 0.00123,
      status: "ok",
    },
    {
      anon_label: "B",
      status: "error",
      error_message: "timeout",
    },
    {
      anon_label: "C",
      text: "dict.fromkeys(your_list) を使うと順序を保持したまま重複を除去できます。",
      input_tokens: 30,
      output_tokens: 55,
      estimated_cost_usd: 0.00145,
      status: "ok",
    },
  ],
};

const MOCK_REVEAL_RESPONSE = {
  reveal: [
    {
      anon_label: "A",
      display_name: "Claude 3.5 Haiku",
      vendor: "Anthropic",
      explanation: "簡潔さ重視の回答スタイルが特徴的でした。",
    },
    {
      anon_label: "B",
      display_name: "Llama 3.1 405B",
      vendor: "Meta",
      explanation: "このモデルは今回タイムアウトしました。",
    },
    {
      anon_label: "C",
      display_name: "Claude 3.5 Sonnet",
      vendor: "Anthropic",
      explanation: "順序保持まで踏み込んだ丁寧な回答が特徴的でした。",
    },
  ],
  total_estimated_cost_usd: 0.00268,
};

const MOCK_MODELS_RESPONSE = {
  quiz_master_model: "amazon.nova-micro-v1:0",
  default_answer_model_set: ["us.anthropic.claude-3-5-sonnet-20241022-v2:0"],
  models: [
    {
      id: "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
      display_name: "Claude 3.5 Sonnet",
      vendor: "Anthropic",
      input_per_1m_usd: 3.0,
      output_per_1m_usd: 15.0,
      is_default_answer_candidate: true,
      is_quiz_master_default: false,
    },
    {
      id: "amazon.nova-micro-v1:0",
      display_name: "Nova Micro",
      vendor: "Amazon",
      input_per_1m_usd: 0.035,
      output_per_1m_usd: 0.14,
      is_default_answer_candidate: false,
      is_quiz_master_default: true,
    },
  ],
};

const MOCK_PLAYGROUND_RESPONSE = {
  model_id: "amazon.nova-micro-v1:0",
  display_name: "Nova Micro",
  vendor: "Amazon",
  text: "これはモックの回答です。",
  input_tokens: 12,
  output_tokens: 20,
  estimated_cost_usd: 0.00001,
  status: "ok",
  error_message: null,
};

/* ===========================================================
 * 状態
 * =========================================================== */
const state = {
  genres: [],
  selectedGenreKey: null,
  selectedPromptTemplateIndex: null,
  sessionId: null,
  answers: [],
  revealed: false,
  catalog: null,
  selectedAnswerModelIds: new Set(),
  selectedQuizMasterModelId: null,
  lengthHintChars: null,
  currentView: "quiz",
  playgroundSelectedModelId: null,
  customPrompt: "",
};

/* ===========================================================
 * DOM参照
 * =========================================================== */
const el = {
  screenGenre: document.getElementById("screen-genre"),
  screenLoading: document.getElementById("screen-loading"),
  screenQuiz: document.getElementById("screen-quiz"),
  screenPlayground: document.getElementById("screen-playground"),
  loadingText: document.getElementById("loading-text"),
  genreList: document.getElementById("genre-list"),
  promptTemplateList: document.getElementById("prompt-template-list"),
  btnRandom: document.getElementById("btn-random"),
  btnStart: document.getElementById("btn-start"),
  promptText: document.getElementById("prompt-text"),
  answersGrid: document.getElementById("answers-grid"),
  btnReveal: document.getElementById("btn-reveal"),
  btnRestart: document.getElementById("btn-restart"),
  navQuiz: document.getElementById("nav-quiz"),
  navPlayground: document.getElementById("nav-playground"),
  advancedSettings: document.querySelector(".advanced-settings"),
  answerModelList: document.getElementById("answer-model-list"),
  modelSelectionWarning: document.getElementById("model-selection-warning"),
  customPromptInput: document.getElementById("custom-prompt-input"),
  quizMasterSelect: document.getElementById("quiz-master-select"),
  maxOutputTokensSelect: document.getElementById("max-output-tokens-select"),
  playgroundModelList: document.getElementById("playground-model-list"),
  playgroundSelectedModel: document.getElementById("playground-selected-model"),
  playgroundPromptInput: document.getElementById("playground-prompt-input"),
  btnPlaygroundSend: document.getElementById("btn-playground-send"),
  playgroundResult: document.getElementById("playground-result"),
};

/* ===========================================================
 * 画面遷移ユーティリティ
 * =========================================================== */
function showScreen(name) {
  el.screenGenre.classList.add("hidden");
  el.screenLoading.classList.add("hidden");
  el.screenQuiz.classList.add("hidden");
  el.screenPlayground.classList.add("hidden");

  if (name === "genre") el.screenGenre.classList.remove("hidden");
  if (name === "loading") el.screenLoading.classList.remove("hidden");
  if (name === "quiz") el.screenQuiz.classList.remove("hidden");
  if (name === "playground") el.screenPlayground.classList.remove("hidden");
}

function showLoading(message) {
  el.loadingText.textContent = message || "読み込み中...";
  showScreen("loading");
}

/* ===========================================================
 * API呼び出し
 * =========================================================== */

/**
 * ジャンル一覧を取得する。
 * GET /api/quiz/genres を呼び、{ genres: [...] } を返す。
 * USE_MOCK=true の場合はモックデータを返す。
 */
async function fetchGenres() {
  if (USE_MOCK) {
    return MOCK_GENRES_RESPONSE;
  }
  const res = await fetch("/api/quiz/genres");
  if (!res.ok) {
    throw new Error(`ジャンル一覧の取得に失敗しました (status: ${res.status})`);
  }
  return res.json();
}

/**
 * クイズを開始する。
 * POST /api/quiz/start に
 * { genre, model_ids, quiz_master_model_id, length_hint_chars } を送り、
 * お題+回答一覧を受け取る。
 * options.modelIds / options.quizMasterModelId が未指定/空なら該当キーはnullで送る(=従来通りランダム/デフォルト)。
 * USE_MOCK=true の場合はモックデータを返す。
 */
async function startQuiz(genreKey, options = {}) {
  if (USE_MOCK) {
    return MOCK_START_RESPONSE;
  }
  const { modelIds, quizMasterModelId } = options;
  const body = {
    genre: genreKey,
    model_ids: modelIds && modelIds.length > 0 ? modelIds : null,
    quiz_master_model_id: quizMasterModelId || null,
    length_hint_chars: options.lengthHintChars ?? null,
    custom_prompt: options.customPrompt ?? null,
    prompt_template_index:
      options.promptTemplateIndex != null ? options.promptTemplateIndex : null,
  };
  const res = await fetch("/api/quiz/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`クイズの開始に失敗しました (status: ${res.status})`);
  }
  return res.json();
}

/**
 * 正解を取得する。
 * POST /api/quiz/{session_id}/reveal を呼び、reveal配列と合計コストを受け取る。
 * USE_MOCK=true の場合はモックデータを返す。
 */
async function revealAnswers(sessionId) {
  if (USE_MOCK) {
    return MOCK_REVEAL_RESPONSE;
  }
  const res = await fetch(`/api/quiz/${encodeURIComponent(sessionId)}/reveal`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(`正解の取得に失敗しました (status: ${res.status})`);
  }
  return res.json();
}

/**
 * モデルカタログを取得する。
 * GET /api/models を呼び、{ quiz_master_model, default_answer_model_set, models } を返す。
 * USE_MOCK=true の場合はモックデータを返す。
 */
async function fetchModelCatalog() {
  if (USE_MOCK) {
    return MOCK_MODELS_RESPONSE;
  }
  const res = await fetch("/api/models");
  if (!res.ok) {
    throw new Error(`モデル一覧の取得に失敗しました (status: ${res.status})`);
  }
  return res.json();
}

/**
 * フリースペースでモデルにプロンプトを1回投げる。
 * POST /api/playground/invoke に { model_id, prompt } を送る。
 * USE_MOCK=true の場合はモックデータを返す。
 */
async function fetchPlaygroundInvoke(modelId, prompt) {
  if (USE_MOCK) {
    return MOCK_PLAYGROUND_RESPONSE;
  }
  const res = await fetch("/api/playground/invoke", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId, prompt }),
  });
  if (!res.ok) {
    let detail = null;
    try {
      detail = await res.json();
    } catch (_err) {
      /* ignore parse failure */
    }
    const err = new Error(`モデル呼び出しに失敗しました (status: ${res.status})`);
    err.detail = detail;
    throw err;
  }
  return res.json();
}

/* ===========================================================
 * 画面1: ジャンル選択
 * =========================================================== */

/**
 * ジャンル一覧を画面に描画する。
 * 各ジャンルはボタンとして表示し、クリックで選択状態にする。
 */
function renderGenreList() {
  el.genreList.innerHTML = "";
  state.genres.forEach((genre) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "genre-btn";
    btn.dataset.genreKey = genre.key;

    const label = document.createElement("span");
    label.className = "genre-label";
    label.textContent = genre.label;

    const desc = document.createElement("span");
    desc.className = "genre-desc";
    desc.textContent = genre.description || "";

    btn.appendChild(label);
    btn.appendChild(desc);
    btn.addEventListener("click", () => selectGenre(genre.key));

    el.genreList.appendChild(btn);
  });
}

/**
 * ジャンルを選択状態にする。選択中のボタンをハイライトし、
 * クイズ開始ボタンを有効化する。
 */
function selectGenre(genreKey) {
  state.selectedGenreKey = genreKey;
  // 別ジャンルのテンプレートindexを引きずらないよう、ジャンル切り替え時は必ずリセットする
  state.selectedPromptTemplateIndex = null;

  const buttons = el.genreList.querySelectorAll(".genre-btn");
  buttons.forEach((btn) => {
    btn.classList.toggle("selected", btn.dataset.genreKey === genreKey);
  });

  renderPromptTemplateList(genreKey);

  refreshStartButtonState();
}

/**
 * 「クイズ開始」ボタンのdisabled状態を再計算する。
 * お題(ジャンル選択 or 自由入力)が決まっていて、かつ回答モデルの手動選択が
 * 0件(ランダム自動選択)か2件以上(比較が成立する最低数)の場合のみ有効化する。
 * 1件だけの手動選択は、比較に必要な最低成功数(min_successful_models=2)を
 * 満たせず必ず失敗するため、ここで防ぐ。
 */
function refreshStartButtonState() {
  const hasTopic = Boolean(state.selectedGenreKey) || state.customPrompt.trim().length > 0;
  const modelCount = state.selectedAnswerModelIds.size;
  const validModelSelection = modelCount === 0 || modelCount >= 2;
  el.btnStart.disabled = !(hasTopic && validModelSelection);
  if (el.modelSelectionWarning) {
    el.modelSelectionWarning.classList.toggle("hidden", validModelSelection);
  }
}

/**
 * 選択中ジャンルの prompt_templates 一覧をラジオボタン形式で描画する。
 * 何も選ばなければ従来通りランダムのまま(未選択状態を許容する)。
 */
function renderPromptTemplateList(genreKey) {
  if (!el.promptTemplateList) return;
  el.promptTemplateList.innerHTML = "";

  const genre = state.genres.find((g) => g.key === genreKey);
  const templates = genre ? genre.prompt_templates || [] : [];

  templates.forEach((templateText, index) => {
    const label = document.createElement("label");
    label.className = "prompt-template-item";

    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "prompt-template";
    radio.value = String(index);
    radio.checked = state.selectedPromptTemplateIndex === index;
    radio.addEventListener("change", () => {
      state.selectedPromptTemplateIndex = index;
    });

    const text = document.createElement("span");
    text.className = "prompt-template-text";
    text.textContent = templateText;

    label.appendChild(radio);
    label.appendChild(text);
    el.promptTemplateList.appendChild(label);
  });
}

/**
 * ジャンル一覧の中からランダムに1つ選択する。
 */
function selectRandomGenre() {
  if (state.genres.length === 0) return;
  const idx = Math.floor(Math.random() * state.genres.length);
  selectGenre(state.genres[idx].key);
}

/**
 * ジャンル選択画面を初期化する。ジャンル一覧をAPIから取得して表示する。
 */
async function initGenreScreen() {
  showLoading("ジャンルを読み込み中...");
  try {
    const [genresData] = await Promise.all([
      fetchGenres(),
      loadModelCatalogIfNeeded().catch((err) => {
        console.error("モデルカタログの取得に失敗しました", err);
      }),
    ]);
    state.genres = genresData.genres || [];
    renderGenreList();
    if (state.catalog) {
      renderAnswerModelCheckboxes();
      renderQuizMasterSelect();
    }
    showScreen("genre");
  } catch (err) {
    console.error(err);
    el.genreList.innerHTML = `<p class="answer-text error-text">ジャンル一覧の取得に失敗しました。ページを再読み込みしてください。</p>`;
    showScreen("genre");
  }
}

/**
 * state.catalog が未取得なら取得してキャッシュする。取得済みなら何もしない。
 */
async function loadModelCatalogIfNeeded() {
  if (state.catalog) return state.catalog;
  const data = await fetchModelCatalog();
  state.catalog = data;
  return data;
}

/**
 * モデルIDから推論プロファイルの短いラベルを返す。
 * "global."で始まるIDはGlobal Cross-Region推論プロファイル、"us."で始まるIDは
 * Geo Cross-Region推論プロファイル、それ以外はin-region直接呼び出し(region常にus-east-1固定)。
 */
function getInferenceProfileLabel(modelId) {
  if (modelId.startsWith("global.")) return "Global";
  if (modelId.startsWith("us.")) return "Geo";
  return "in-region";
}

/**
 * 回答候補モデルのチェックボックス一覧を描画する(is_default_answer_candidate === true のみ)。
 */
function renderAnswerModelCheckboxes() {
  if (!el.answerModelList || !state.catalog) return;
  el.answerModelList.innerHTML = "";
  const candidates = (state.catalog.models || []).filter(
    (m) => m.is_default_answer_candidate === true
  );
  candidates.forEach((model) => {
    const label = document.createElement("label");
    label.className = "model-checkbox-item";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = model.id;
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        state.selectedAnswerModelIds.add(model.id);
      } else {
        state.selectedAnswerModelIds.delete(model.id);
      }
      updateAnswerModelCheckboxesDisabledState();
      refreshStartButtonState();
    });

    const text = document.createElement("span");
    text.textContent = `${model.display_name} (${model.vendor})`;

    const pricing = document.createElement("span");
    pricing.className = "model-pricing";
    pricing.textContent = `入力: $${model.input_per_1m_usd}/1M, 出力: $${model.output_per_1m_usd}/1M ・ ${getInferenceProfileLabel(model.id)}`;

    label.appendChild(checkbox);
    label.appendChild(text);
    label.appendChild(pricing);
    el.answerModelList.appendChild(label);
  });

  updateAnswerModelCheckboxesDisabledState();
}

/**
 * 回答モデルのチェックボックスを、選択済み件数が上限(4件)に達しているかに応じて
 * 無効化/有効化する。選択済みのチェックボックスは常に操作可能なままにする。
 */
function updateAnswerModelCheckboxesDisabledState() {
  if (!el.answerModelList) return;
  const checkboxes = el.answerModelList.querySelectorAll('input[type="checkbox"]');
  checkboxes.forEach((checkbox) => {
    checkbox.disabled = state.selectedAnswerModelIds.size >= 4 && !checkbox.checked;
  });
}

/**
 * 解説モデル選択用の <select> を描画する。
 * デフォルト値は is_quiz_master_default === true のモデル。
 */
function renderQuizMasterSelect() {
  if (!el.quizMasterSelect || !state.catalog) return;
  el.quizMasterSelect.innerHTML = "";

  let defaultModelId = null;
  (state.catalog.models || []).forEach((model) => {
    const option = document.createElement("option");
    option.value = model.id;
    option.textContent = `${model.display_name} (${model.vendor})`;
    if (model.is_quiz_master_default) {
      defaultModelId = model.id;
    }
    el.quizMasterSelect.appendChild(option);
  });

  if (defaultModelId) {
    el.quizMasterSelect.value = defaultModelId;
  }
  state.selectedQuizMasterModelId = el.quizMasterSelect.value || null;

  el.quizMasterSelect.addEventListener("change", () => {
    state.selectedQuizMasterModelId = el.quizMasterSelect.value || null;
  });
}

/* ===========================================================
 * 画面2: お題+回答表示
 * =========================================================== */

/**
 * 1件の回答カードのDOM要素を生成する。
 * status === "error" の場合はエラー表示にする。
 */
function buildAnswerCard(answer) {
  const card = document.createElement("div");
  card.className = "answer-card";
  card.dataset.anonLabel = answer.anon_label;

  const isError = answer.status === "error";
  if (isError) {
    card.classList.add("error-card");
  }

  const header = document.createElement("div");
  header.className = "card-header";
  const anonLabel = document.createElement("span");
  anonLabel.className = "anon-label";
  anonLabel.textContent = answer.anon_label;
  header.appendChild(anonLabel);
  card.appendChild(header);

  const isEmpty = !isError && !(answer.text && answer.text.trim());

  const text = document.createElement("p");
  if (isError) {
    text.className = "answer-text error-text";
    let msg = "(このモデルは応答できませんでした)";
    if (answer.error_message) {
      msg += ` [${answer.error_message}]`;
    }
    text.textContent = msg;
  } else if (isEmpty) {
    text.className = "answer-text empty-text";
    text.textContent = "(この文字数設定では有効な回答を得られませんでした)";
  } else {
    text.className = "answer-text";
    text.textContent = answer.text || "";
  }
  card.appendChild(text);

  if (!isError && !isEmpty && answer.truncated) {
    const truncatedNote = document.createElement("p");
    truncatedNote.className = "truncated-note";
    truncatedNote.textContent = "※文字数制限により途中で終了しています";
    card.appendChild(truncatedNote);
  }

  // トークン数・概算コストは、これらの値から回答内容の長さ等が推測でき
  // 匿名性の手がかりになりうるため、reveal(正解発表)まで表示しない。
  // reveal時に applyRevealToCard() が追記する。

  return card;
}

/**
 * 回答一覧を画面に描画する。
 */
function renderAnswers() {
  el.answersGrid.innerHTML = "";
  state.answers.forEach((answer) => {
    el.answersGrid.appendChild(buildAnswerCard(answer));
  });
}

/**
 * クイズ画面(お題+回答)を初期化する。
 */
function renderQuizScreen(data) {
  el.promptText.textContent = data.prompt_text || "";
  renderAnswers();

  el.btnReveal.disabled = false;
  el.btnReveal.textContent = "正解を見る";

  showScreen("quiz");
}

/**
 * 「クイズ開始」ボタン押下時の処理。
 * 選択中のジャンルでクイズを開始し、お題+回答画面へ遷移する。
 */
async function handleStartQuiz() {
  const trimmedCustomPrompt = state.customPrompt.trim();
  if (!state.selectedGenreKey && !trimmedCustomPrompt) return;

  showLoading("お題を生成中...");
  try {
    const data = await startQuiz(state.selectedGenreKey || "random", {
      modelIds: Array.from(state.selectedAnswerModelIds),
      quizMasterModelId: state.selectedQuizMasterModelId,
      lengthHintChars: state.lengthHintChars,
      customPrompt: trimmedCustomPrompt || null,
      promptTemplateIndex: state.selectedPromptTemplateIndex,
    });
    state.sessionId = data.session_id;
    state.answers = data.answers || [];
    state.revealed = false;
    renderQuizScreen(data);
  } catch (err) {
    console.error(err);
    showLoading("お題の取得に失敗しました。しばらくして再度お試しください。");
  }
}

/* ===========================================================
 * 画面3: 正解表示(reveal)
 * =========================================================== */

/**
 * 1枚の回答カードに正解情報(モデル名・ベンダー・解説)を追記する。
 * anon_label で対応するカードを引き当てる。
 */
function applyRevealToCard(revealItem) {
  const card = el.answersGrid.querySelector(
    `.answer-card[data-anon-label="${cssEscape(revealItem.anon_label)}"]`
  );
  if (!card) return;

  card.classList.add("revealed");

  const info = document.createElement("div");
  info.className = "reveal-info";

  const model = document.createElement("p");
  model.className = "reveal-model";
  model.textContent = revealItem.display_name || "(不明なモデル)";
  info.appendChild(model);

  if (revealItem.vendor) {
    const vendor = document.createElement("p");
    vendor.className = "reveal-vendor";
    vendor.textContent = revealItem.vendor;
    info.appendChild(vendor);
  }

  if (revealItem.explanation) {
    const explanation = document.createElement("p");
    explanation.className = "reveal-explanation";
    explanation.textContent = revealItem.explanation;
    info.appendChild(explanation);
  }

  if (revealItem.input_tokens != null || revealItem.output_tokens != null) {
    const meta = document.createElement("div");
    meta.className = "answer-meta";

    const inputItem = document.createElement("span");
    inputItem.className = "meta-item";
    inputItem.innerHTML = `<span class="meta-label">入力トークン:</span><span>${revealItem.input_tokens ?? "-"}</span>`;

    const outputItem = document.createElement("span");
    outputItem.className = "meta-item";
    outputItem.innerHTML = `<span class="meta-label">出力トークン:</span><span>${revealItem.output_tokens ?? "-"}</span>`;

    const latencyItem = document.createElement("span");
    latencyItem.className = "meta-item";
    latencyItem.innerHTML = `<span class="meta-label">応答時間:</span><span>${
      revealItem.latency_seconds != null ? revealItem.latency_seconds.toFixed(1) + "秒" : "-"
    }</span>`;

    meta.appendChild(inputItem);
    meta.appendChild(outputItem);

    const model = (state.catalog?.models || []).find((m) => m.id === revealItem.model_id);
    if (model) {
      const inputPriceItem = document.createElement("span");
      inputPriceItem.className = "meta-item";
      inputPriceItem.innerHTML = `<span class="meta-label">入力単価:</span><span>$${model.input_per_1m_usd}/1M</span>`;

      const outputPriceItem = document.createElement("span");
      outputPriceItem.className = "meta-item";
      outputPriceItem.innerHTML = `<span class="meta-label">出力単価:</span><span>$${model.output_per_1m_usd}/1M <span class="profile-tag">${getInferenceProfileLabel(revealItem.model_id)}</span></span>`;

      meta.appendChild(inputPriceItem);
      meta.appendChild(outputPriceItem);
    }

    meta.appendChild(latencyItem);
    info.appendChild(meta);
  }

  card.appendChild(info);
}

/**
 * CSS属性セレクタ用に文字列をエスケープする(簡易実装)。
 */
function cssEscape(value) {
  if (window.CSS && typeof window.CSS.escape === "function") {
    return window.CSS.escape(String(value));
  }
  return String(value).replace(/["\\]/g, "\\$&");
}

/**
 * 「正解を見る」ボタン押下時の処理。
 * reveal APIを呼び、各カードに正解情報(モデル名・単価等)を追記する。
 * reveal後は「正解を見る」ボタンを無効化する。
 */
async function handleReveal() {
  if (!state.sessionId || state.revealed) return;

  showLoading("正解を確認中...");
  try {
    const data = await revealAnswers(state.sessionId);
    showScreen("quiz");

    (data.reveal || []).forEach((item) => applyRevealToCard(item));

    state.revealed = true;
    el.btnReveal.disabled = true;
    el.btnReveal.textContent = "正解表示済み";
  } catch (err) {
    console.error(err);
    showScreen("quiz");
    window.alert("正解の取得に失敗しました。しばらくして再度お試しください。");
  }
}

/* ===========================================================
 * 「もう一度」ボタン
 * =========================================================== */

/**
 * クイズ状態をリセットしてジャンル選択画面に戻る。
 */
function handleRestart() {
  state.selectedGenreKey = null;
  state.selectedPromptTemplateIndex = null;
  state.sessionId = null;
  state.answers = [];
  state.revealed = false;

  el.btnStart.disabled = true;
  el.genreList.querySelectorAll(".genre-btn").forEach((btn) => {
    btn.classList.remove("selected");
  });
  if (el.promptTemplateList) el.promptTemplateList.innerHTML = "";

  showScreen("genre");
}

/* ===========================================================
 * 画面4: フリースペース(単発チャット)
 * =========================================================== */

/**
 * フリースペースのモデル一覧をカード形式で描画する。
 * クリックで選択状態にし、送信ボタンの有効/無効を更新する。
 */
function renderPlaygroundModelList() {
  if (!el.playgroundModelList || !state.catalog) return;
  el.playgroundModelList.innerHTML = "";

  (state.catalog.models || []).forEach((model) => {
    const card = document.createElement("div");
    card.className = "playground-model-card";
    card.dataset.modelId = model.id;
    if (model.id === state.playgroundSelectedModelId) {
      card.classList.add("selected");
    }

    const name = document.createElement("span");
    name.className = "model-name";
    name.textContent = model.display_name;

    const vendor = document.createElement("span");
    vendor.className = "model-vendor";
    vendor.textContent = model.vendor;

    const pricing = document.createElement("span");
    pricing.className = "model-pricing";
    pricing.textContent = `入力: $${model.input_per_1m_usd}/1M, 出力: $${model.output_per_1m_usd}/1M ・ ${getInferenceProfileLabel(model.id)}`;

    card.appendChild(name);
    card.appendChild(vendor);
    card.appendChild(pricing);

    card.addEventListener("click", () => selectPlaygroundModel(model.id));

    el.playgroundModelList.appendChild(card);
  });
}

/**
 * フリースペースで使うモデルを選択状態にする。
 */
function selectPlaygroundModel(modelId) {
  state.playgroundSelectedModelId = modelId;

  const cards = el.playgroundModelList.querySelectorAll(".playground-model-card");
  cards.forEach((card) => {
    card.classList.toggle("selected", card.dataset.modelId === modelId);
  });

  const model = (state.catalog?.models || []).find((m) => m.id === modelId);
  el.playgroundSelectedModel.textContent = model
    ? `選択中: ${model.display_name} (${model.vendor})`
    : "";

  updatePlaygroundSendButtonState();
}

/**
 * 送信ボタンのdisabled状態を、モデル選択済みかつプロンプト入力済みかで更新する。
 */
function updatePlaygroundSendButtonState() {
  const hasModel = Boolean(state.playgroundSelectedModelId);
  const hasPrompt = el.playgroundPromptInput.value.trim().length > 0;
  el.btnPlaygroundSend.disabled = !(hasModel && hasPrompt);
}

/**
 * フリースペース画面を初期化する。
 * state.catalog が未取得ならAPIから取得してから一覧を描画する。
 */
async function initPlaygroundScreen() {
  if (!state.catalog) {
    showLoading("モデル一覧を読み込み中...");
    try {
      await loadModelCatalogIfNeeded();
    } catch (err) {
      console.error(err);
      showScreen("playground");
      el.playgroundModelList.innerHTML = `<p class="answer-text error-text">モデル一覧の取得に失敗しました。ページを再読み込みしてください。</p>`;
      return;
    }
  }
  renderPlaygroundModelList();
  showScreen("playground");
}

/**
 * 「送信」ボタン押下時の処理。
 * 選択中のモデル+入力中のプロンプトでフリースペースAPIを呼び、結果を表示する。
 */
async function handlePlaygroundSend() {
  if (!state.playgroundSelectedModelId) return;
  const prompt = el.playgroundPromptInput.value.trim();
  if (!prompt) return;

  const originalLabel = el.btnPlaygroundSend.textContent;
  el.btnPlaygroundSend.disabled = true;
  el.btnPlaygroundSend.textContent = "送信中...";
  el.playgroundResult.classList.add("hidden");
  el.playgroundResult.classList.remove("error");

  try {
    const data = await fetchPlaygroundInvoke(state.playgroundSelectedModelId, prompt);
    renderPlaygroundResult(data);
  } catch (err) {
    console.error(err);
    const message =
      err.detail?.detail?.error === "unknown_model_id"
        ? "不明なモデルIDです。"
        : err.message || "モデル呼び出しに失敗しました。";
    el.playgroundResult.textContent = message;
    el.playgroundResult.classList.add("error");
    el.playgroundResult.classList.remove("hidden");
  } finally {
    el.btnPlaygroundSend.textContent = originalLabel;
    updatePlaygroundSendButtonState();
  }
}

/**
 * フリースペースの実行結果を表示する。status === "error" の場合はエラー表示にする。
 */
function renderPlaygroundResult(data) {
  el.playgroundResult.innerHTML = "";
  el.playgroundResult.classList.remove("hidden");

  const isError = data.status === "error";
  el.playgroundResult.classList.toggle("error", isError);

  const header = document.createElement("p");
  header.style.fontWeight = "700";
  header.textContent = `${data.display_name} (${data.vendor})`;
  el.playgroundResult.appendChild(header);

  if (isError) {
    const msg = document.createElement("p");
    msg.textContent = data.error_message || "(このモデルは応答できませんでした)";
    el.playgroundResult.appendChild(msg);
    return;
  }

  const text = document.createElement("p");
  text.textContent = data.text || "";
  el.playgroundResult.appendChild(text);

  const meta = document.createElement("p");
  meta.className = "answer-meta";
  const latencyText =
    data.latency_seconds != null ? `${data.latency_seconds.toFixed(1)}秒` : "-";
  const model = (state.catalog?.models || []).find((m) => m.id === data.model_id);
  const priceText = model
    ? ` / 入力単価: $${model.input_per_1m_usd}/1M / 出力単価: $${model.output_per_1m_usd}/1M (${getInferenceProfileLabel(data.model_id)})`
    : "";
  meta.textContent = `入力トークン: ${data.input_tokens ?? "-"} / 出力トークン: ${
    data.output_tokens ?? "-"
  }${priceText} / 応答時間: ${latencyText}`;
  el.playgroundResult.appendChild(meta);
}

/* ===========================================================
 * ナビゲーション(クイズ / フリースペース)
 * =========================================================== */

/**
 * ナビボタン押下時の処理。viewに応じて画面を切り替える。
 * "quiz": クイズが進行中(sessionIdあり)ならquiz画面、そうでなければgenre画面。
 * "playground": フリースペース画面を初期化して表示。
 */
function handleNavClick(view) {
  state.currentView = view;

  el.navQuiz.classList.toggle("active", view === "quiz");
  el.navPlayground.classList.toggle("active", view === "playground");

  if (view === "quiz") {
    if (state.sessionId) {
      showScreen("quiz");
    } else {
      showScreen("genre");
    }
  } else if (view === "playground") {
    initPlaygroundScreen();
  }
}

/* ===========================================================
 * 初期化・イベント登録
 * =========================================================== */
function bindEvents() {
  el.btnRandom.addEventListener("click", selectRandomGenre);
  el.btnStart.addEventListener("click", handleStartQuiz);
  el.btnReveal.addEventListener("click", handleReveal);
  el.btnRestart.addEventListener("click", handleRestart);
  el.navQuiz.addEventListener("click", () => handleNavClick("quiz"));
  el.navPlayground.addEventListener("click", () => handleNavClick("playground"));
  el.btnPlaygroundSend.addEventListener("click", handlePlaygroundSend);
  el.playgroundPromptInput.addEventListener("input", updatePlaygroundSendButtonState);
  el.maxOutputTokensSelect.addEventListener("change", () => {
    const rawValue = el.maxOutputTokensSelect.value;
    state.lengthHintChars = rawValue === "" ? null : Number(rawValue);
  });
  el.customPromptInput.addEventListener("input", () => {
    state.customPrompt = el.customPromptInput.value;
    refreshStartButtonState();
  });
}

/**
 * 回答の長さ選択の初期値(HTML側の selected 属性)を state.lengthHintChars に反映する。
 * ページ初期表示時に一度だけ呼ぶ。
 */
function syncLengthHintCharsFromSelect() {
  const rawValue = el.maxOutputTokensSelect.value;
  state.lengthHintChars = rawValue === "" ? null : Number(rawValue);
}

function init() {
  bindEvents();
  syncLengthHintCharsFromSelect();
  initGenreScreen();
}

document.addEventListener("DOMContentLoaded", init);
